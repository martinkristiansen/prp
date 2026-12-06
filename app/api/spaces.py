import uuid
from flask import Blueprint, request, jsonify, abort, make_response
from pydantic import ValidationError
from sqlalchemy import select, func

from app.core.auth import get_current_account, get_current_actor
from app.core.authorization import ROLE_CAPABILITIES, authorize_space_access, get_space_entity
from app.core.module_registry import (
    UnknownModuleError,
    get_space_module_states,
    list_enabled_module_keys,
    seed_default_space_modules,
    set_space_module_enabled,
)
from app.database import get_db_session
from app.models.identity import Role, Space, SpaceMembership, User
from app.models.inventory import Container, Item
from app.schemas.events import SpaceOwnershipInitializedPayload
from app.schemas.identity import CreateSpaceSchema, SpaceModulesListOut, SpaceModuleUpdate
from app.services.event_service import emit_event
from app.services.identity_service import ensure_identity_records_for_user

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
    """List only Spaces where the authenticated actor holds an ACTIVE SpaceMembership (or legacy User)."""
    session = get_db_session()
    hint_space_id = _parse_optional_space_hint()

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
    else:
        actor = get_current_actor(session, hint_space_id)
        stmt = (
            select(Space, User, Role)
            .join(User, User.space_id == Space.id)
            .join(Role, (Role.id == User.role_id) & (Role.space_id == Space.id))
        )
        if actor.subject_id:
            stmt = stmt.where(User.subject_id == actor.subject_id)
        else:
            stmt = stmt.where(User.id == actor.id)

        stmt = stmt.order_by(Space.created_at.asc())
        raw_rows = session.execute(stmt).all()
        # Exclude any Space where a SpaceMembership row exists for this user and is REVOKED
        rows = []
        for sp, usr, rl in raw_rows:
            mem = session.execute(
                select(SpaceMembership).where(
                    SpaceMembership.id == usr.id,
                    SpaceMembership.space_id == sp.id,
                )
            ).scalar_one_or_none()
            if mem is not None and mem.status != "ACTIVE":
                continue
            rows.append((sp, usr, rl))

    spaces_out: list[dict] = []
    seen_space_ids: set[uuid.UUID] = set()
    for sp, _usr, rl in rows:
        if sp.id in seen_space_ids:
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
    """Create a brand-new empty Space (zero demo data) owned by the authenticated actor."""
    session = get_db_session()
    hint_space_id = _parse_optional_space_hint()
    actor = get_current_actor(session, hint_space_id)

    role = get_space_entity(session, Role, actor.space_id, actor.role_id)
    role_name = role.name if role else ""
    if "space:write" not in ROLE_CAPABILITIES.get(role_name, set()):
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

    new_user = User(
        id=uuid.uuid4(),
        space_id=new_space.id,
        role_id=owner_role.id,
        subject_id=actor.subject_id,
        email=actor.email,
    )
    session.add(new_user)
    session.flush()

    ensure_identity_records_for_user(session, new_user)
    seed_default_space_modules(session, new_space.id)

    init_payload = SpaceOwnershipInitializedPayload(
        space_id=str(new_space.id),
        space_name=new_space.name,
        owner_user_id=str(new_user.id),
        created_via="space_switcher",
    ).model_dump(exclude_none=True)
    emit_event(
        session,
        space_id=new_space.id,
        actor_id=new_user.id,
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
