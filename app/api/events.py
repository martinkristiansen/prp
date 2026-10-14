import math
import uuid
from datetime import datetime
from flask import Blueprint, request, jsonify
from sqlalchemy import select, func
from app.database import get_db_session
from app.models import Event
from app.schemas import EventOut, PaginatedEventsOut
from app.services.event_service import sanitize_payload
from app.api.auth import authorize_space_access

events_bp = Blueprint("events", __name__)


@events_bp.route("/api/spaces/<uuid:space_id>/events", methods=["GET"])
def list_events(space_id: uuid.UUID):
    """
    Authenticated, read-only and paginated event-history activity log.
    Requires 'space:read' capability.
    Enforces space isolation, pagination bounds, optional event filtering,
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

    # 3. Calculate total count for pagination metadata
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = session.execute(count_stmt).scalar() or 0

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    has_next = page < total_pages
    has_prev = page > 1

    # 4. Fetch page results sorted by timestamp descending, then id descending
    offset = (page - 1) * page_size
    page_stmt = stmt.order_by(Event.timestamp.desc(), Event.id.desc()).offset(offset).limit(page_size)
    events = session.execute(page_stmt).scalars().all()

    # 5. Sanitize payloads defensively to guarantee no credential leaks
    event_list = [
        EventOut(
            id=e.id,
            space_id=e.space_id,
            actor_id=e.actor_id,
            event_type=e.event_type,
            timestamp=e.timestamp,
            payload=sanitize_payload(e.payload),
        )
        for e in events
    ]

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
