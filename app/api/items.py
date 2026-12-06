import json
import uuid
from decimal import Decimal
from flask import Blueprint, request, jsonify
from pydantic import ValidationError
from sqlalchemy import select, or_, func, cast, Text
from sqlalchemy.exc import IntegrityError
from app.database import get_db_session
from app.models.inventory import Container, Item, ItemTemplate, VALID_ITEM_DOMAINS
from app.schemas.inventory import ItemCreate, BatchItemCreate, ItemUpdate, ItemOut, ItemSearchOut
from app.services.inventory_service import (
    InventoryNotFoundError,
    InventoryValidationError,
    create_item as svc_create_item,
    create_items_batch as svc_create_items_batch,
    update_item as svc_update_item,
)
from app.services.media_service import build_primary_media_maps
from app.core.authorization import authorize_space_access
from app.core.module_registry import (
    get_enabled_item_domains,
    module_for_item_domain,
    require_any_module_enabled,
    require_module_enabled,
)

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
    domain_param = request.args.get("domain", "").strip()
    exclude_domain_param = request.args.get("exclude_domain", "").strip()

    enabled_domains = get_enabled_item_domains(session, space_id)
    if domain_param:
        requested_domains = [d.strip().upper() for d in domain_param.split(",") if d.strip()]
        for d in requested_domains:
            if d in VALID_ITEM_DOMAINS and d not in enabled_domains:
                require_module_enabled(space_id, module_for_item_domain(d), session=session)

    if not enabled_domains:
        return jsonify([]), 200

    # Strict space isolation + active module domain filtering
    stmt = select(Item).where(Item.space_id == space_id, Item.domain.in_(enabled_domains))

    if domain_param:
        allowed_domains = [d.strip().upper() for d in domain_param.split(",") if d.strip()]
        if allowed_domains:
            stmt = stmt.where(Item.domain.in_(allowed_domains))

    if exclude_domain_param:
        excluded_domains = [d.strip().upper() for d in exclude_domain_param.split(",") if d.strip()]
        if excluded_domains:
            stmt = stmt.where(Item.domain.notin_(excluded_domains))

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

    item_media_map = build_primary_media_maps(
        session, space_id, item_ids=[item.id for item in items]
    )["items"]

    results: list[dict] = []
    for item in items:
        path, direct_c_name = resolve_path(item.container_id)
        item_out = ItemOut.model_validate(item)
        media_info = item_media_map.get(item.id)
        if media_info:
            item_out.primary_media_id = media_info["primary_media_id"]
            item_out.thumbnail_url = media_info["thumbnail_url"]
            item_out.image_url = media_info["image_url"]
            item_out.primary_media_origin = media_info.get("primary_media_origin")
        item_data = item_out.model_dump(mode="json")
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
    require_any_module_enabled(space_id, ("inventory", "food"), primary_module="inventory", session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = ItemCreate.model_validate(data)
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": json.loads(e.json())}), 422

    effective_domain = payload.domain
    if effective_domain is None and payload.template_id is not None:
        tpl_domain = session.execute(
            select(ItemTemplate.domain).where(
                ItemTemplate.id == payload.template_id,
                ItemTemplate.space_id == space_id,
            )
        ).scalar_one_or_none()
        if tpl_domain:
            effective_domain = tpl_domain

    require_module_enabled(space_id, module_for_item_domain(effective_domain), session=session)

    try:
        item = svc_create_item(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            container_id=container_id,
            payload=payload,
        )
        out_data = ItemOut.model_validate(item).model_dump(mode="json")
        session.commit()
        return jsonify(out_data), 201
    except InventoryNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except InventoryValidationError as exc:
        session.rollback()
        body = {"error": str(exc)}
        if exc.error_code:
            body["error_code"] = exc.error_code
        return jsonify(body), 400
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
    require_any_module_enabled(space_id, ("inventory", "food"), primary_module="inventory", session=session)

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

    template_domains: dict[uuid.UUID, str] = {}
    tpl_ids = {it.template_id for it in batch_payload.items if it.domain is None and it.template_id is not None}
    if tpl_ids:
        for tid, tdom in session.execute(
            select(ItemTemplate.id, ItemTemplate.domain).where(
                ItemTemplate.space_id == space_id,
                ItemTemplate.id.in_(tpl_ids),
            )
        ).all():
            template_domains[tid] = tdom

    required_mods = {
        module_for_item_domain(it.domain or (template_domains.get(it.template_id) if it.template_id else None))
        for it in batch_payload.items
    }
    for mod in required_mods:
        require_module_enabled(space_id, mod, session=session)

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

    try:
        created_items = svc_create_items_batch(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            container_id=container_id,
            items=batch_payload.items,
        )
        out_list = [ItemOut.model_validate(i).model_dump(mode="json") for i in created_items]
        session.commit()
        return jsonify({
            "dry_run": False,
            "count": len(out_list),
            "items": out_list,
        }), 201
    except InventoryNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except InventoryValidationError as exc:
        session.rollback()
        body = {"error": str(exc)}
        if exc.error_code:
            body["error_code"] = exc.error_code
        return jsonify(body), 400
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
    require_any_module_enabled(space_id, ("inventory", "food"), primary_module="inventory", session=session)

    existing_item = session.execute(
        select(Item).where(Item.id == item_id, Item.space_id == space_id)
    ).scalar_one_or_none()
    if existing_item is not None:
        require_module_enabled(space_id, module_for_item_domain(existing_item.domain), session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        patch_data = ItemUpdate.model_validate(data)
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": json.loads(e.json())}), 422

    if patch_data.domain is not None:
        require_module_enabled(space_id, module_for_item_domain(patch_data.domain), session=session)

    try:
        item = svc_update_item(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            item_id=item_id,
            patch_data=patch_data,
            trigger_restock=True,
        )
        item_out = ItemOut.model_validate(item)
        media_info = build_primary_media_maps(session, space_id, item_ids=[item.id])["items"].get(item.id)
        if media_info:
            item_out.primary_media_id = media_info["primary_media_id"]
            item_out.thumbnail_url = media_info["thumbnail_url"]
            item_out.image_url = media_info["image_url"]
            item_out.primary_media_origin = media_info.get("primary_media_origin")
        out_data = item_out.model_dump(mode="json")
        session.commit()
        return jsonify(out_data), 200
    except InventoryNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except InventoryValidationError as exc:
        session.rollback()
        body = {"error": str(exc)}
        if exc.error_code:
            body["error_code"] = exc.error_code
        return jsonify(body), 400
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise
