import json
import uuid
from decimal import Decimal
from flask import Blueprint, request, jsonify
from pydantic import ValidationError
from sqlalchemy import select, or_, func, cast, Text
from sqlalchemy.exc import IntegrityError
from app.database import get_db_session
from app.models import Container, Item
from app.schemas import ItemCreate, BatchItemCreate, ItemUpdate, ItemOut, ItemSearchOut
from app.services.event_service import emit_event
from app.api.auth import authorize_space_access

items_bp = Blueprint("items", __name__)


@items_bp.route("/api/spaces/<uuid:space_id>/items/search", methods=["GET"])
def search_items(space_id: uuid.UUID):
    """
    Global item search and filtering across the space.
    Requires 'space:read' capability.
    Query parameters:
      - q: free text search matching item name, tags, or metadata
      - tag: filter by specific tag in tags array
      - status: filter by item status (e.g. AVAILABLE, IN_USE)

    Returns matching items enriched with their container hierarchy path.
    """
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")

    q = request.args.get("q", "").strip()
    tag = request.args.get("tag", "").strip()
    status = request.args.get("status", "").strip()

    # Strict space isolation
    stmt = select(Item).where(Item.space_id == space_id)

    if status:
        stmt = stmt.where(func.upper(Item.status) == status.upper())

    if tag:
        stmt = stmt.where(cast(Item.tags, Text).ilike(f'%"{tag}"%'))

    if q:
        stmt = stmt.where(
            or_(
                Item.name.ilike(f"%{q}%"),
                cast(Item.item_metadata, Text).ilike(f"%{q}%"),
                cast(Item.tags, Text).ilike(f"%{q}%"),
            )
        )

    stmt = stmt.order_by(Item.name)
    items = session.execute(stmt).scalars().all()

    # Accurate in-memory post-filtering for tag and query
    if tag:
        tag_lower = tag.lower()
        items = [i for i in items if any(t.lower() == tag_lower for t in (i.tags or []))]

    if q:
        q_lower = q.lower()
        items = [
            i for i in items
            if q_lower in i.name.lower()
            or any(q_lower in str(v).lower() for v in (i.item_metadata or {}).values())
            or any(q_lower in t.lower() for t in (i.tags or []))
        ]

    # Pre-fetch all containers in space to resolve full hierarchy path
    containers = session.execute(
        select(Container).where(Container.space_id == space_id)
    ).scalars().all()
    container_map = {c.id: c for c in containers}

    def resolve_path(container_id: uuid.UUID | None) -> tuple[str, str]:
        if not container_id or container_id not in container_map:
            return "Unknown Location", "Unknown"
        curr = container_map[container_id]
        direct_name = curr.name
        chain: list[str] = []
        visited: set[uuid.UUID] = set()
        ptr: Container | None = curr
        while ptr and ptr.id not in visited:
            visited.add(ptr.id)
            chain.append(ptr.name)
            ptr = container_map.get(ptr.parent_id) if ptr.parent_id else None
        chain.reverse()
        return " > ".join(chain), direct_name

    results: list[dict] = []
    for item in items:
        path, direct_c_name = resolve_path(item.container_id)
        item_data = ItemOut.model_validate(item).model_dump(mode="json")
        item_data["path"] = path
        item_data["container_name"] = direct_c_name
        results.append(item_data)

    return jsonify(results), 200


@items_bp.route("/api/spaces/<uuid:space_id>/containers/<uuid:container_id>/items", methods=["POST"])
def create_item(space_id: uuid.UUID, container_id: uuid.UUID):
    """
    Add a new item to a container within the space and emit ITEM_CREATED event.
    Requires 'space:write' capability.
    """
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    # Strict space isolation: ensure container belongs to this space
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
        payload = ItemCreate.model_validate(data)
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": json.loads(e.json())}), 422

    # Invariant 4: Reject mismatched container_id if specified in payload
    if payload.container_id is not None and payload.container_id != container_id:
        return jsonify({"error": "Mismatched container_id in route parameter and request payload"}), 400

    item = Item(
        id=uuid.uuid4(),
        space_id=space_id,
        container_id=container_id,
        name=payload.name,
        quantity=float(payload.quantity),
        unit=payload.unit,
        status=payload.status,
        tags=payload.tags,
        item_metadata=payload.item_metadata,
    )

    try:
        session.add(item)
        session.flush()

        emit_event(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            event_type="ITEM_CREATED",
            payload={
                "item_id": str(item.id),
                "container_id": str(item.container_id),
                "name": item.name,
                "quantity": str(item.quantity),
                "unit": item.unit,
                "status": item.status,
                "tags": item.tags,
                "item_metadata": item.item_metadata,
            }
        )
        out_data = ItemOut.model_validate(item).model_dump(mode="json")
        session.commit()
        return jsonify(out_data), 201
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@items_bp.route("/api/spaces/<uuid:space_id>/containers/<uuid:container_id>/items/batch", methods=["POST"])
def create_items_batch(space_id: uuid.UUID, container_id: uuid.UUID):
    """
    Atomically create multiple items in a selected container within the space
    and emit one ITEM_CREATED event per created item (PRP-CAP-018).
    Supports optional dry_run=true preview mode.
    Requires 'space:write' capability.
    """
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    # Strict space isolation: ensure container belongs to this space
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
        batch_payload = BatchItemCreate.model_validate(data)
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": json.loads(e.json())}), 422

    # Invariant 4: Reject mismatched container_id if specified in any item payload
    for idx, item_payload in enumerate(batch_payload.items):
        if item_payload.container_id is not None and item_payload.container_id != container_id:
            return jsonify({
                "error": f"Mismatched container_id in item at index {idx} and route parameter"
            }), 400

    if batch_payload.dry_run:
        preview_items = [
            {
                "name": p.name,
                "quantity": str(p.quantity),
                "unit": p.unit,
                "status": p.status,
                "tags": p.tags,
                "item_metadata": p.item_metadata,
                "container_id": str(container_id),
                "space_id": str(space_id),
            }
            for p in batch_payload.items
        ]
        return jsonify({
            "dry_run": True,
            "count": len(preview_items),
            "items": preview_items,
        }), 200

    created_items: list[Item] = []
    try:
        for item_payload in batch_payload.items:
            item = Item(
                id=uuid.uuid4(),
                space_id=space_id,
                container_id=container_id,
                name=item_payload.name,
                quantity=float(item_payload.quantity),
                unit=item_payload.unit,
                status=item_payload.status,
                tags=item_payload.tags,
                item_metadata=item_payload.item_metadata,
            )
            session.add(item)
            created_items.append(item)

        session.flush()

        for item in created_items:
            emit_event(
                session=session,
                space_id=space_id,
                actor_id=user.id,
                event_type="ITEM_CREATED",
                payload={
                    "item_id": str(item.id),
                    "container_id": str(item.container_id),
                    "name": item.name,
                    "quantity": str(item.quantity),
                    "unit": item.unit,
                    "status": item.status,
                    "tags": item.tags,
                    "item_metadata": item.item_metadata,
                    "batch": True,
                }
            )

        out_list = [ItemOut.model_validate(i).model_dump(mode="json") for i in created_items]
        session.commit()
        return jsonify({
            "dry_run": False,
            "count": len(out_list),
            "items": out_list,
        }), 201
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@items_bp.route("/api/spaces/<uuid:space_id>/items/<uuid:item_id>", methods=["PATCH"])
def update_item(space_id: uuid.UUID, item_id: uuid.UUID):
    """
    Update item details or move it to another container.
    Emits ITEM_MOVED when container_id changes, otherwise ITEM_UPDATED.
    Requires 'space:write' capability.
    """
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    # Strict space isolation
    item = session.execute(
        select(Item).where(
            Item.id == item_id,
            Item.space_id == space_id
        )
    ).scalar_one_or_none()
    if not item:
        return jsonify({"error": "Item not found in this space"}), 404

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        patch_data = ItemUpdate.model_validate(data)
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": json.loads(e.json())}), 422

    updates = patch_data.model_dump(exclude_unset=True)
    if not updates:
        return jsonify(ItemOut.model_validate(item).model_dump(mode="json")), 200

    is_moved = False
    old_container_id = item.container_id

    # Check container move
    if "container_id" in updates:
        new_container_id = updates["container_id"]
        if new_container_id is None:
            return jsonify({"error": "container_id cannot be null"}), 400
        if new_container_id != old_container_id:
            target_container = session.execute(
                select(Container).where(
                    Container.id == new_container_id,
                    Container.space_id == space_id
                )
            ).scalar_one_or_none()
            if not target_container:
                return jsonify({"error": "Target container not found in this space"}), 400

            item.container_id = new_container_id
            is_moved = True

    # Update mutable fields
    if "name" in updates:
        item.name = updates["name"]
    if "quantity" in updates:
        item.quantity = float(updates["quantity"])
    if "unit" in updates:
        item.unit = updates["unit"]
    if "status" in updates:
        item.status = updates["status"]
    if "tags" in updates:
        item.tags = updates["tags"]
    if "item_metadata" in updates:
        item.item_metadata = updates["item_metadata"]

    serialized_updates = {
        k: str(v) if isinstance(v, (uuid.UUID, Decimal)) else v
        for k, v in updates.items()
    }

    try:
        session.flush()

        if is_moved:
            emit_event(
                session=session,
                space_id=space_id,
                actor_id=user.id,
                event_type="ITEM_MOVED",
                payload={
                    "item_id": str(item.id),
                    "old_container_id": str(old_container_id),
                    "new_container_id": str(item.container_id),
                    "updates": serialized_updates,
                }
            )
        else:
            emit_event(
                session=session,
                space_id=space_id,
                actor_id=user.id,
                event_type="ITEM_UPDATED",
                payload={
                    "item_id": str(item.id),
                    "updates": serialized_updates,
                }
            )

        out_data = ItemOut.model_validate(item).model_dump(mode="json")
        session.commit()
        return jsonify(out_data), 200
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise
