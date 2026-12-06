import uuid
from flask import Blueprint, request, jsonify, abort, make_response
from pydantic import ValidationError
from sqlalchemy import select, func

from app.core.auth import _resolve_auth_mode, get_current_account, get_current_actor, require_current_account
from app.core.authorization import (
    ROLE_CAPABILITIES,
    authorize_space_access,
    get_space_entity,
    is_membership_expired,
    is_membership_guest,
)
from app.core.module_registry import (
    UnknownModuleError,
    get_space_module_states,
    list_enabled_module_keys,
    seed_default_space_modules,
    set_space_module_enabled,
)
from app.database import get_db_session
from app.models.identity import MemberProfile, Role, Space, SpaceMembership
from app.models.inventory import Container, Item
from app.schemas.events import SpaceOwnershipInitializedPayload
from app.schemas.identity import CreateSpaceSchema, SpaceModulesListOut, SpaceModuleUpdate
from app.services.event_service import emit_event
from app.services.identity_service import create_membership_with_identity

spaces_bp = Blueprint("spaces", __name__)


def _parse_optional_space_hint() -> uuid.UUID | None:
    raw = request.args.get("space_id") or request.args.get("current_space_id")
    if not raw or not raw.strip():
        return None
    try:
        return uuid.UUID(raw.strip())
    except ValueError:
        abort(make_response(jsonify({"error": "Invalid space_id format"}), 400))


def _serialize_space_summary(
    space: Space,
    role_name: str,
    container_count: int,
    item_count: int,
    enabled_modules: list[str] | None = None,
) -> dict:
    return {
        "id": str(space.id),
        "name": space.name,
        "role": role_name,
        "container_count": container_count,
        "item_count": item_count,
        "is_empty": container_count == 0 and item_count == 0,
        "enabled_modules": enabled_modules if enabled_modules is not None else [],
        "created_at": space.created_at.isoformat() if space.created_at else None,
    }


@spaces_bp.route("/api/spaces", methods=["GET"])
def list_user_spaces():
    """List only Spaces where the authenticated actor holds an ACTIVE, unexpired SpaceMembership."""
    session = get_db_session()
    hint_space_id = _parse_optional_space_hint()
    _, is_production = _resolve_auth_mode()

    # Check if caller authenticates as a valid ACTIVE UserAccount (supports 0-membership accounts -> {"spaces": []})
    account = get_current_account(session)
    if account is not None:
        stmt = (
            select(Space, SpaceMembership, Role)
            .join(SpaceMembership, SpaceMembership.space_id == Space.id)
            .join(Role, (Role.id == SpaceMembership.role_id) & (Role.space_id == Space.id))
            .where(
                SpaceMembership.user_account_id == account.id,
                SpaceMembership.status == "ACTIVE",
            )
            .order_by(Space.created_at.asc())
        )
        rows = session.execute(stmt).all()
    elif is_production:
        return jsonify({"error": "Unauthorized: Account not recognized"}), 401
    else:
        actor = get_current_actor(session, hint_space_id)
        stmt = (
            select(Space, SpaceMembership, Role)
            .join(SpaceMembership, SpaceMembership.space_id == Space.id)
            .join(Role, (Role.id == SpaceMembership.role_id) & (Role.space_id == Space.id))
            .where(SpaceMembership.status == "ACTIVE")
        )
        if actor.user_account_id is not None:
            stmt = stmt.where(SpaceMembership.user_account_id == actor.user_account_id)
        else:
            stmt = stmt.where(SpaceMembership.id == actor.id)

        stmt = stmt.order_by(Space.created_at.asc())
        rows = session.execute(stmt).all()

    spaces_out: list[dict] = []
    seen_space_ids: set[uuid.UUID] = set()
    for sp, mem, rl in rows:
        if sp.id in seen_space_ids:
            continue
        linked_profile = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == sp.id,
                MemberProfile.membership_id == mem.id,
            )
        ).scalar_one_or_none()
        if is_membership_expired(mem, linked_profile):
            continue
        seen_space_ids.add(sp.id)
        c_cnt = int(
            session.execute(
                select(func.count(Container.id)).where(Container.space_id == sp.id)
            ).scalar_one()
            or 0
        )
        i_cnt = int(
            session.execute(
                select(func.count(Item.id)).where(Item.space_id == sp.id)
            ).scalar_one()
            or 0
        )
        spaces_out.append(
            _serialize_space_summary(
                sp,
                rl.name,
                c_cnt,
                i_cnt,
                enabled_modules=list_enabled_module_keys(session, sp.id),
            )
        )

    return jsonify({"spaces": spaces_out}), 200


@spaces_bp.route("/api/spaces", methods=["POST"])
def create_empty_space():
    """
    Create a brand-new empty Space (zero demo data) owned by the authenticated actor.
    Requires at least one ACTIVE, unexpired, non-GUEST SpaceMembership with `space:write` (`DEC-002`, `BUG-002`).
    """
    session = get_db_session()
    account = require_current_account(session)

    memberships_with_roles = session.execute(
        select(SpaceMembership, Role)
        .join(Role, (Role.id == SpaceMembership.role_id) & (Role.space_id == SpaceMembership.space_id))
        .where(
            SpaceMembership.user_account_id == account.id,
            SpaceMembership.status == "ACTIVE",
        )
        .order_by(SpaceMembership.created_at.asc(), SpaceMembership.id.asc())
    ).all()

    can_create_space = False
    for mem, role in memberships_with_roles:
        if "space:write" not in ROLE_CAPABILITIES.get(role.name, set()):
            continue
        linked_profile = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == mem.space_id,
                MemberProfile.membership_id == mem.id,
            )
        ).scalar_one_or_none()
        if is_membership_expired(mem, linked_profile) or is_membership_guest(mem, linked_profile):
            continue
        can_create_space = True
        break

    if not can_create_space:
        return jsonify({"error": "Forbidden: Role does not have permission to create spaces"}), 403

    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid JSON payload"}), 400

    try:
        data = CreateSpaceSchema.model_validate(payload)
    except ValidationError as exc:
        return jsonify({"error": exc.errors()[0]["msg"] if exc.errors() else "Validation error"}), 400

    new_space = Space(id=uuid.uuid4(), name=data.name)
    session.add(new_space)
    session.flush()

    owner_role = Role(id=uuid.uuid4(), space_id=new_space.id, name="OWNER")
    member_role = Role(id=uuid.uuid4(), space_id=new_space.id, name="MEMBER")
    viewer_role = Role(id=uuid.uuid4(), space_id=new_space.id, name="VIEWER")
    session.add_all([owner_role, member_role, viewer_role])
    session.flush()

    _, new_membership, _ = create_membership_with_identity(
        session=session,
        space_id=new_space.id,
        role_id=owner_role.id,
        subject_id=account.subject_id,
        email=account.email,
        identity_provider=account.identity_provider,
    )
    seed_default_space_modules(session, new_space.id)

    init_payload = SpaceOwnershipInitializedPayload(
        space_id=str(new_space.id),
        space_name=new_space.name,
        owner_user_id=str(new_membership.id),
        created_via="space_switcher",
    ).model_dump(exclude_none=True)
    emit_event(
        session,
        space_id=new_space.id,
        actor_id=new_membership.id,
        event_type="SPACE_OWNERSHIP_INITIALIZED",
        payload=init_payload,
    )
    enabled_modules = list_enabled_module_keys(session, new_space.id)
    session.commit()

    return jsonify(_serialize_space_summary(new_space, "OWNER", 0, 0, enabled_modules=enabled_modules)), 201


@spaces_bp.route("/api/spaces/<uuid:space_id>/modules", methods=["GET"])
def list_space_modules(space_id: uuid.UUID):
    """List module activation states for a Space (requires 'space:read')."""
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")
    states = get_space_module_states(session, space_id)
    out = SpaceModulesListOut(
        space_id=space_id,
        enabled_modules=[m.module_key for m in states if m.enabled],
        modules=states,
    )
    return jsonify(out.model_dump(mode="json")), 200


@spaces_bp.route("/api/spaces/<uuid:space_id>/modules/<string:module_key>", methods=["PATCH"])
def update_space_module(space_id: uuid.UUID, module_key: str):
    """Enable or disable a configurable module for a Space (OWNER / 'space:admin' only)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = SpaceModuleUpdate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": exc.errors()}), 422

    try:
        updated = set_space_module_enabled(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            module_key=module_key,
            enabled=payload.enabled,
            config_json=payload.config_json,
        )
        session.commit()
        return jsonify(updated.model_dump(mode="json")), 200
    except UnknownModuleError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
