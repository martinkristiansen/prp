import uuid
from flask import Blueprint, request, jsonify, abort, make_response
from pydantic import ValidationError
from sqlalchemy import select, func

from app.api.auth import get_current_actor, ROLE_CAPABILITIES
from app.database import get_db_session
from app.models import Space, Role, User, Container, Item
from app.schemas import CreateSpaceSchema
from app.services.event_service import emit_event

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
) -> dict:
    return {
        "id": str(space.id),
        "name": space.name,
        "role": role_name,
        "container_count": container_count,
        "item_count": item_count,
        "is_empty": container_count == 0 and item_count == 0,
        "created_at": space.created_at.isoformat() if space.created_at else None,
    }


@spaces_bp.route("/api/spaces", methods=["GET"])
def list_user_spaces():
    """List only Spaces where the authenticated actor holds an active User membership."""
    session = get_db_session()
    hint_space_id = _parse_optional_space_hint()
    actor = get_current_actor(session, hint_space_id)

    stmt = (
        select(Space, User, Role)
        .join(User, User.space_id == Space.id)
        .join(Role, Role.id == User.role_id)
    )
    if actor.subject_id:
        stmt = stmt.where(User.subject_id == actor.subject_id)
    else:
        stmt = stmt.where(User.id == actor.id)

    stmt = stmt.order_by(Space.created_at.asc())
    rows = session.execute(stmt).all()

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
        spaces_out.append(_serialize_space_summary(sp, rl.name, c_cnt, i_cnt))

    return jsonify({"spaces": spaces_out}), 200


@spaces_bp.route("/api/spaces", methods=["POST"])
def create_empty_space():
    """Create a brand-new empty Space (zero demo data) owned by the authenticated actor."""
    session = get_db_session()
    hint_space_id = _parse_optional_space_hint()
    actor = get_current_actor(session, hint_space_id)

    role = actor.role or session.get(Role, actor.role_id)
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

    emit_event(
        session,
        space_id=new_space.id,
        actor_id=new_user.id,
        event_type="SPACE_OWNERSHIP_INITIALIZED",
        payload={
            "space_name": new_space.name,
            "owner_subject_id": actor.subject_id,
            "created_via": "space_switcher",
        },
    )
    session.commit()

    return jsonify(_serialize_space_summary(new_space, "OWNER", 0, 0)), 201
