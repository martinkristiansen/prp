import json
import uuid
from flask import Blueprint, request, jsonify
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError, ResourceClosedError
from sqlalchemy.orm import Session
from app.database import get_db_session
from app.models.inventory import Container, Item
from app.schemas.inventory import (
    ContainerCreate,
    ContainerDetailOut,
    ContainerOut,
    ContainerTreeOut,
    ContainerUpdate,
    ItemOut,
)
from app.services.event_service import emit_event
from app.services.media_service import build_primary_media_maps
from app.core.authorization import authorize_space_access
from app.core.module_registry import (
    get_enabled_item_domains,
    require_any_module_enabled,
    require_module_enabled,
)

containers_bp = Blueprint("containers", __name__)


class HierarchyValidationError(ValueError):
    """Hierarchy error carrying both human-readable message and machine-readable error_code."""

    def __init__(self, message: str, error_code: str = "ERR_HIERARCHY_INVALID"):
        super().__init__(message)
        self.error_code = error_code


def validate_container_hierarchy(
    session: Session,
    space_id: uuid.UUID,
    container_id: uuid.UUID,
    target_parent_id: uuid.UUID | None
) -> None:
    """
    Validates that nesting container_id under target_parent_id does not create
    a cycle, a self-parent reference, or a cross-space reference.
    Traverses parent chain up to root with cycle and depth detection.
    Raises HierarchyValidationError with client-safe message and error_code if invalid.
    """
    if target_parent_id is None:
        return

    if target_parent_id == container_id:
        raise HierarchyValidationError(
            "A container cannot be its own parent",
            error_code="ERR_SELF_CONTAINMENT",
        )

    curr_id: uuid.UUID | None = target_parent_id
    visited: set[uuid.UUID] = set()
    depth = 0
    max_depth = 100

    while curr_id is not None:
        if curr_id == container_id:
            raise HierarchyValidationError(
                "Circular reference: Cannot place a container inside its own descendant",
                error_code="ERR_CIRCULAR_CONTAINMENT",
            )

        if curr_id in visited:
            raise HierarchyValidationError(
                "Circular reference detected in container hierarchy",
                error_code="ERR_CIRCULAR_CONTAINMENT",
            )

        visited.add(curr_id)
        depth += 1
        if depth > max_depth:
            raise HierarchyValidationError(
                "Container hierarchy depth exceeds maximum allowed limit (100)",
                error_code="ERR_MAX_DEPTH_EXCEEDED",
            )

        parent_row = session.execute(
            select(Container.id, Container.parent_id, Container.space_id).where(
                Container.id == curr_id
            )
        ).first()

        if not parent_row:
            raise HierarchyValidationError(
                "Target parent container not found in this space",
                error_code="ERR_TARGET_NOT_FOUND",
            )

        if parent_row.space_id != space_id:
            raise HierarchyValidationError(
                "Target parent container not found in this space",
                error_code="ERR_TARGET_NOT_FOUND",
            )

        curr_id = parent_row.parent_id


@containers_bp.route("/api/spaces/<uuid:space_id>/containers", methods=["GET"])
def list_containers(space_id: uuid.UUID):
    """
    List all containers for the space.
    Requires 'space:read' capability.
    Supports query parameter ?tree=true for hierarchical nested structure.
    """
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")
    require_any_module_enabled(space_id, ("inventory", "food"), primary_module="inventory", session=session)

    is_tree = request.args.get("tree", "").lower() in ("true", "1", "yes")

    # Strict space_id isolation
    stmt = select(Container).where(Container.space_id == space_id).order_by(Container.name)
    containers = session.execute(stmt).scalars().all()
    c_media_map = build_primary_media_maps(
        session, space_id, container_ids=[c.id for c in containers]
    )["containers"]

    if not is_tree:
        out_list = []
        for c in containers:
            c_out = ContainerOut.model_validate(c)
            media_info = c_media_map.get(c.id)
            if media_info:
                c_out.primary_media_id = media_info["primary_media_id"]
                c_out.thumbnail_url = media_info["thumbnail_url"]
                c_out.image_url = media_info["image_url"]
                c_out.primary_media_origin = media_info.get("primary_media_origin")
            out_list.append(c_out.model_dump(mode="json"))
        return jsonify(out_list), 200

    # Build hierarchical tree structure
    container_map: dict[uuid.UUID, ContainerTreeOut] = {}
    for c in containers:
        media_info = c_media_map.get(c.id, {})
        container_map[c.id] = ContainerTreeOut(
            id=c.id,
            space_id=c.space_id,
            parent_id=c.parent_id,
            name=c.name,
            code=c.code,
            container_type=c.container_type,
            description=c.description,
            primary_media_id=media_info.get("primary_media_id"),
            thumbnail_url=media_info.get("thumbnail_url"),
            image_url=media_info.get("image_url"),
            primary_media_origin=media_info.get("primary_media_origin"),
            created_at=c.created_at,
            updated_at=c.updated_at,
            children=[],
        )

    roots: list[ContainerTreeOut] = []
    for c in containers:
        node = container_map[c.id]
        if c.parent_id and c.parent_id in container_map:
            container_map[c.parent_id].children.append(node)
        else:
            roots.append(node)

    return jsonify([root.model_dump(mode="json") for root in roots]), 200


@containers_bp.route("/api/spaces/<uuid:space_id>/containers", methods=["POST"])
def create_container(space_id: uuid.UUID):
    """
    Create a new container within a space and emit CONTAINER_CREATED event.
    Requires 'space:write' capability.
    """
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")
    require_module_enabled(space_id, "inventory", session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = ContainerCreate.model_validate(data)
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": json.loads(e.json())}), 422

    # Strict space isolation: verify parent container exists within this space
    if payload.parent_id is not None:
        parent = session.execute(
            select(Container).where(
                Container.id == payload.parent_id,
                Container.space_id == space_id
            )
        ).scalar_one_or_none()
        if not parent:
            return jsonify({
                "error": "Parent container not found in this space",
                "error_code": "ERR_TARGET_NOT_FOUND",
            }), 400

    # Fast-check for duplicate code within the space
    if payload.code is not None:
        existing = session.execute(
            select(Container).where(
                Container.space_id == space_id,
                Container.code == payload.code
            )
        ).scalar_one_or_none()
        if existing:
            return jsonify({"error": f"Container code '{payload.code}' already exists in this space"}), 409

    container = Container(
        id=uuid.uuid4(),
        space_id=space_id,
        parent_id=payload.parent_id,
        name=payload.name,
        code=payload.code,
        container_type=payload.container_type,
        description=payload.description,
    )

    try:
        session.add(container)
        session.flush()

        # Emit CONTAINER_CREATED with verified actor_id
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            event_type="CONTAINER_CREATED",
            payload={
                "container_id": str(container.id),
                "name": container.name,
                "code": container.code,
                "container_type": container.container_type,
                "parent_id": str(container.parent_id) if container.parent_id else None,
                "has_description": bool(container.description and container.description.strip()),
            }
        )
        out_data = ContainerOut.model_validate(container).model_dump(mode="json")
        session.commit()
        return jsonify(out_data), 201
    except (IntegrityError, OperationalError, ResourceClosedError) as exc:
        session.rollback()
        err_msg = str(getattr(exc, "orig", exc))
        if "uq_space_container_code" in err_msg or "code" in err_msg.lower() or "unique" in err_msg.lower() or "closed" in err_msg.lower() or "locked" in err_msg.lower():
            return jsonify({"error": f"Container code '{payload.code}' already exists in this space"}), 409
        return jsonify({"error": "Database integrity error", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@containers_bp.route("/api/spaces/<uuid:space_id>/containers/<uuid:container_id>", methods=["GET"])
def get_container(space_id: uuid.UUID, container_id: uuid.UUID):
    """
    Fetch single container details along with its child containers and stored items.
    Requires 'space:read' capability.
    """
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")
    require_module_enabled(space_id, "inventory", session=session)

    # Strict space_id isolation
    container = session.execute(
        select(Container).where(
            Container.id == container_id,
            Container.space_id == space_id
        )
    ).scalar_one_or_none()
    if not container:
        return jsonify({"error": "Container not found in this space"}), 404

    # Fetch direct child containers
    children = session.execute(
        select(Container).where(
            Container.parent_id == container_id,
            Container.space_id == space_id
        ).order_by(Container.name)
    ).scalars().all()

    # Fetch items stored in this container, respecting enabled item domains (e.g. hide FOOD when food disabled)
    enabled_domains = get_enabled_item_domains(session, space_id)
    items = (
        session.execute(
            select(Item).where(
                Item.container_id == container_id,
                Item.space_id == space_id,
                Item.domain.in_(enabled_domains),
            ).order_by(Item.name)
        ).scalars().all()
        if enabled_domains
        else []
    )

    media_maps = build_primary_media_maps(
        session,
        space_id,
        container_ids=[container.id, *[c.id for c in children]],
        item_ids=[i.id for i in items],
    )
    self_media = media_maps["containers"].get(container.id, {})

    def _enrich_child(c: Container) -> ContainerOut:
        out = ContainerOut.model_validate(c)
        info = media_maps["containers"].get(c.id)
        if info:
            out.primary_media_id = info["primary_media_id"]
            out.thumbnail_url = info["thumbnail_url"]
            out.image_url = info["image_url"]
            out.primary_media_origin = info.get("primary_media_origin")
        return out

    def _enrich_item(it: Item) -> ItemOut:
        out = ItemOut.model_validate(it)
        info = media_maps["items"].get(it.id)
        if info:
            out.primary_media_id = info["primary_media_id"]
            out.thumbnail_url = info["thumbnail_url"]
            out.image_url = info["image_url"]
            out.primary_media_origin = info.get("primary_media_origin")
        return out

    detail = ContainerDetailOut(
        id=container.id,
        space_id=container.space_id,
        parent_id=container.parent_id,
        name=container.name,
        code=container.code,
        container_type=container.container_type,
        description=container.description,
        primary_media_id=self_media.get("primary_media_id"),
        thumbnail_url=self_media.get("thumbnail_url"),
        image_url=self_media.get("image_url"),
        primary_media_origin=self_media.get("primary_media_origin"),
        created_at=container.created_at,
        updated_at=container.updated_at,
        children=[_enrich_child(c) for c in children],
        items=[_enrich_item(i) for i in items],
    )
    return jsonify(detail.model_dump(mode="json")), 200


@containers_bp.route("/api/spaces/<uuid:space_id>/containers/<uuid:container_id>", methods=["PATCH"])
def update_container(space_id: uuid.UUID, container_id: uuid.UUID):
    """
    Update container details or move it (parent_id).
    Emits CONTAINER_MOVED when parent_id changes, otherwise CONTAINER_UPDATED.
    Requires 'space:write' capability.
    """
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")
    require_module_enabled(space_id, "inventory", session=session)

    # Strict space_id isolation
    container = session.execute(
        select(Container).where(
            Container.id == container_id,
            Container.space_id == space_id
        )
    ).scalar_one_or_none()
    if not container:
        return jsonify({"error": "Container not found in this space"}), 404

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        patch_data = ContainerUpdate.model_validate(data)
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": json.loads(e.json())}), 422

    updates = patch_data.model_dump(exclude_unset=True)
    if not updates:
        return jsonify(ContainerOut.model_validate(container).model_dump(mode="json")), 200

    is_moved = False
    old_parent_id = container.parent_id

    # Validate moving / parent update (lock Space on PG before hierarchy DFS — RISK-001)
    if "parent_id" in updates:
        new_parent_id = updates["parent_id"]
        if new_parent_id != old_parent_id:
            from app.models.identity import Space

            space_stmt = select(Space.id).where(Space.id == space_id)
            bind = session.get_bind()
            if bind is not None and bind.dialect.name == "postgresql":
                space_stmt = space_stmt.with_for_update()
            session.execute(space_stmt).scalar_one_or_none()
            try:
                validate_container_hierarchy(session, space_id, container.id, new_parent_id)
            except HierarchyValidationError as e:
                return jsonify({"error": str(e), "error_code": e.error_code}), 400
            except ValueError as e:
                return jsonify({"error": str(e), "error_code": "ERR_HIERARCHY_INVALID"}), 400

            container.parent_id = new_parent_id
            is_moved = True

    # Validate unique code if modified
    if "code" in updates and updates["code"] is not None:
        new_code = updates["code"]
        existing = session.execute(
            select(Container).where(
                Container.space_id == space_id,
                Container.code == new_code,
                Container.id != container.id
            )
        ).scalar_one_or_none()
        if existing:
            return jsonify({"error": f"Container code '{new_code}' already exists in this space"}), 409
        container.code = new_code
    elif "code" in updates and updates["code"] is None:
        container.code = None

    # Update other mutable fields (reject explicit null on non-nullable fields — DISC-009)
    if "name" in updates:
        if updates["name"] is None:
            return jsonify({"error": "Field 'name' cannot be null"}), 400
        container.name = updates["name"]
    if "container_type" in updates:
        if updates["container_type"] is None:
            return jsonify({"error": "Field 'container_type' cannot be null"}), 400
        container.container_type = updates["container_type"]
    if "description" in updates:
        container.description = updates["description"]

    # Emit event with verified actor_id (scrub free-text description per BUG-009 / OD-06)
    serialized_updates = {}
    for k, v in updates.items():
        if k == "description":
            serialized_updates["has_description"] = bool(v and str(v).strip())
        else:
            serialized_updates[k] = str(v) if isinstance(v, uuid.UUID) else v

    try:
        session.flush()

        if is_moved:
            emit_event(
                session=session,
                space_id=space_id,
                actor_id=user.id,
                event_type="CONTAINER_MOVED",
                payload={
                    "container_id": str(container.id),
                    "old_parent_id": str(old_parent_id) if old_parent_id else None,
                    "new_parent_id": str(container.parent_id) if container.parent_id else None,
                    "updates": serialized_updates,
                }
            )
        else:
            emit_event(
                session=session,
                space_id=space_id,
                actor_id=user.id,
                event_type="CONTAINER_UPDATED",
                payload={
                    "container_id": str(container.id),
                    "updates": serialized_updates,
                }
            )

        out_data = ContainerOut.model_validate(container).model_dump(mode="json")
        session.commit()
        return jsonify(out_data), 200
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        if "uq_space_container_code" in err_msg or "code" in err_msg.lower() or "unique" in err_msg.lower():
            return jsonify({"error": f"Container code '{updates.get('code')}' already exists in this space"}), 409
        return jsonify({"error": "Database integrity error", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise

