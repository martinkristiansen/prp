import math
import uuid
from datetime import datetime
from flask import Blueprint, request, jsonify
from sqlalchemy import select, func
from app.database import get_db_session
from app.models.events import Event
from app.models.inventory import Container, Item
from app.schemas.events import EventOut, PaginatedEventsOut
from app.services.event_service import sanitize_payload
from app.core.authorization import authorize_space_access

events_bp = Blueprint("events", __name__)


def _collect_subtree_container_ids(
    root_container_id: uuid.UUID,
    containers_rows: list[tuple[uuid.UUID, uuid.UUID | None, str]],
) -> set[str]:
    """Return string UUIDs of root_container_id and all recursive descendant containers."""
    children_by_parent: dict[str, list[str]] = {}
    for cid, pid, _ in containers_rows:
        if pid is not None:
            children_by_parent.setdefault(str(pid), []).append(str(cid))

    subtree: set[str] = set()
    stack = [str(root_container_id)]
    while stack:
        current = stack.pop()
        if current not in subtree:
            subtree.add(current)
            stack.extend(children_by_parent.get(current, []))
    return subtree


def _event_matches_container_subtree(
    payload: dict,
    subtree_container_ids: set[str],
    subtree_item_ids: set[str],
) -> bool:
    """Return True if an event payload pertains to a container subtree or its items."""
    if not isinstance(payload, dict):
        return False

    container_keys = (
        "container_id",
        "old_container_id",
        "new_container_id",
        "parent_id",
        "old_parent_id",
        "new_parent_id",
    )
    for key in container_keys:
        val = payload.get(key)
        if val and str(val) in subtree_container_ids:
            return True

    for item_key in ("item_id", "asset_id"):
        item_val = payload.get(item_key)
        if item_val and str(item_val) in subtree_item_ids:
            return True

    return False


@events_bp.route("/api/spaces/<uuid:space_id>/events", methods=["GET"])
def list_events(space_id: uuid.UUID):
    """
    Authenticated, read-only and paginated event-history activity log.
    Requires 'space:read' capability.
    Enforces space isolation, pagination bounds, optional event filtering
    (including hierarchical container_id and item_id scopes),
    and payload credential redaction.
    """
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")

    # 1. Parse and validate pagination parameters
    try:
        page = int(request.args.get("page", 1))
        if page < 1:
            return jsonify({"error": "Query parameter 'page' must be greater than or equal to 1"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid 'page' parameter; must be an integer"}), 400

    try:
        page_size = int(request.args.get("page_size", request.args.get("limit", 50)))
        if page_size < 1 or page_size > 100:
            return jsonify({"error": "Query parameter 'page_size' must be between 1 and 100"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid 'page_size' parameter; must be an integer"}), 400

    # Optional scope filters: container_id (recursive subtree) and item_id
    container_id_str = request.args.get("container_id")
    target_container_uuid: uuid.UUID | None = None
    if container_id_str:
        try:
            target_container_uuid = uuid.UUID(container_id_str.strip())
        except ValueError:
            return jsonify({"error": "Invalid 'container_id' format; must be a valid UUID"}), 400

    item_id_str = request.args.get("item_id")
    target_item_id: str | None = None
    if item_id_str:
        try:
            target_item_id = str(uuid.UUID(item_id_str.strip()))
        except ValueError:
            return jsonify({"error": "Invalid 'item_id' format; must be a valid UUID"}), 400

    enrich = request.args.get("enrich", "").lower() in ("true", "1", "yes")

    # 2. Build filtered query strictly scoped to space_id
    stmt = select(Event).where(Event.space_id == space_id)

    # Optional filter: event_type
    event_type = request.args.get("event_type")
    if event_type:
        stmt = stmt.where(Event.event_type == event_type.strip())

    # Optional filter: actor_id
    actor_id_str = request.args.get("actor_id")
    if actor_id_str:
        try:
            actor_uuid = uuid.UUID(actor_id_str.strip())
            stmt = stmt.where(Event.actor_id == actor_uuid)
        except ValueError:
            return jsonify({"error": "Invalid 'actor_id' format; must be a valid UUID"}), 400

    # Optional filter: since (from timestamp)
    since_str = request.args.get("since")
    if since_str:
        try:
            since_dt = datetime.fromisoformat(since_str.replace("Z", "+00:00"))
            stmt = stmt.where(Event.timestamp >= since_dt)
        except ValueError:
            return jsonify({"error": "Invalid 'since' timestamp format; expected ISO-8601 string"}), 400

    # Optional filter: until (to timestamp)
    until_str = request.args.get("until")
    if until_str:
        try:
            until_dt = datetime.fromisoformat(until_str.replace("Z", "+00:00"))
            stmt = stmt.where(Event.timestamp <= until_dt)
        except ValueError:
            return jsonify({"error": "Invalid 'until' timestamp format; expected ISO-8601 string"}), 400

    # Load space containers and items when hierarchical filtering or name enrichment is requested
    containers_by_id: dict[str, str] = {}
    items_by_id: dict[str, dict[str, str]] = {}
    subtree_container_ids: set[str] = set()
    subtree_item_ids: set[str] = set()

    if target_container_uuid is not None or target_item_id is not None or enrich:
        c_rows = session.execute(
            select(Container.id, Container.parent_id, Container.name).where(
                Container.space_id == space_id
            )
        ).all()
        for cid, _, cname in c_rows:
            containers_by_id[str(cid)] = cname

        i_rows = session.execute(
            select(Item.id, Item.container_id, Item.name).where(Item.space_id == space_id)
        ).all()
        for iid, icontainer_id, iname in i_rows:
            items_by_id[str(iid)] = {
                "name": iname,
                "container_id": str(icontainer_id),
            }

        if target_container_uuid is not None:
            subtree_container_ids = _collect_subtree_container_ids(target_container_uuid, c_rows)
            subtree_item_ids = {
                iid
                for iid, info in items_by_id.items()
                if info["container_id"] in subtree_container_ids
            }

    offset = (page - 1) * page_size

    # 3 & 4. Calculate total and fetch page results
    if target_container_uuid is not None or target_item_id is not None:
        all_matching_events = (
            session.execute(stmt.order_by(Event.timestamp.desc(), Event.id.desc())).scalars().all()
        )
        if target_item_id is not None:
            filtered_events = [
                e
                for e in all_matching_events
                if isinstance(e.payload, dict)
                and (
                    str(e.payload.get("item_id", "")) == target_item_id
                    or str(e.payload.get("asset_id", "")) == target_item_id
                )
            ]
        else:
            filtered_events = [
                e
                for e in all_matching_events
                if _event_matches_container_subtree(
                    e.payload, subtree_container_ids, subtree_item_ids
                )
            ]

        total = len(filtered_events)
        events = filtered_events[offset : offset + page_size]
    else:
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = session.execute(count_stmt).scalar() or 0

        page_stmt = (
            stmt.order_by(Event.timestamp.desc(), Event.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        events = session.execute(page_stmt).scalars().all()

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    has_next = page < total_pages
    has_prev = page > 1

    # 5. Sanitize payloads defensively (and enrich with entity names if requested)
    event_list = []
    for e in events:
        safe_payload = sanitize_payload(e.payload)
        if enrich and isinstance(safe_payload, dict):
            safe_payload = dict(safe_payload)
            iid = safe_payload.get("item_id")
            if iid and str(iid) in items_by_id:
                item_info = items_by_id[str(iid)]
                safe_payload.setdefault("name", item_info["name"])
                safe_payload.setdefault("container_id", item_info["container_id"])
            aid = safe_payload.get("asset_id")
            if aid and str(aid) in items_by_id:
                asset_info = items_by_id[str(aid)]
                safe_payload.setdefault("asset_name", asset_info["name"])
                if not safe_payload.get("container_id") and asset_info["container_id"]:
                    safe_payload["container_id"] = asset_info["container_id"]
            cid = safe_payload.get("container_id")
            if cid and str(cid) in containers_by_id:
                safe_payload.setdefault("container_name", containers_by_id[str(cid)])
            for c_key, name_key in (
                ("old_container_id", "old_container_name"),
                ("new_container_id", "new_container_name"),
                ("parent_id", "parent_name"),
                ("old_parent_id", "old_parent_name"),
                ("new_parent_id", "new_parent_name"),
            ):
                ref_id = safe_payload.get(c_key)
                if ref_id and str(ref_id) in containers_by_id:
                    safe_payload.setdefault(name_key, containers_by_id[str(ref_id)])

        event_list.append(
            EventOut(
                id=e.id,
                space_id=e.space_id,
                actor_id=e.actor_id,
                event_type=e.event_type,
                timestamp=e.timestamp,
                payload=safe_payload,
            )
        )

    out = PaginatedEventsOut(
        events=event_list,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=has_next,
        has_prev=has_prev,
    )

    return jsonify(out.model_dump(mode="json")), 200
