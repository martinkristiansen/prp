from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError
from sqlalchemy import select

from app.core.authorization import authorize_space_access
from app.core.module_registry import (
    get_enabled_item_domains,
    module_for_item_domain,
    require_any_module_enabled,
    require_module_enabled,
)
from app.database import get_db_session
from app.models.inventory import Item, VALID_ITEM_DOMAINS
from app.schemas.inventory import CreateLifecycleTaskRequest
from app.services.lifecycle_service import (
    LifecycleNotFoundError,
    LifecycleValidationError,
    create_task_from_lifecycle_alert,
    list_lifecycle_alerts,
)

lifecycle_bp = Blueprint("lifecycle", __name__)


@lifecycle_bp.route("/api/spaces/<uuid:space_id>/lifecycle/alerts", methods=["GET"])
def get_lifecycle_alerts(space_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")

    domain = request.args.get("domain")
    enabled_domains = get_enabled_item_domains(session, space_id)
    if domain and domain.strip() and domain.strip().upper() != "ALL":
        requested_domains = [d.strip().upper() for d in domain.split(",") if d.strip()]
        for d in requested_domains:
            if d in VALID_ITEM_DOMAINS and d not in enabled_domains:
                require_module_enabled(space_id, module_for_item_domain(d), session=session)
    require_any_module_enabled(
        space_id, ("inventory", "food"), primary_module="inventory", session=session
    )
    effective_domain = (
        ",".join(sorted(enabled_domains))
        if (not domain or not domain.strip() or domain.strip().upper() == "ALL")
        else domain
    )

    within_days_raw = request.args.get("within_days")
    within_days: int | None = None
    if within_days_raw is not None and within_days_raw.strip() != "":
        try:
            within_days = int(within_days_raw)
        except ValueError:
            return jsonify({"error": "within_days must be an integer"}), 400

    try:
        res = list_lifecycle_alerts(
            session=session,
            space_id=space_id,
            domain=effective_domain,
            within_days=within_days,
        )
        return jsonify(res.model_dump(mode="json")), 200
    except LifecycleValidationError as exc:
        return jsonify({"error": str(exc)}), 400


@lifecycle_bp.route(
    "/api/spaces/<uuid:space_id>/lifecycle/alerts/<uuid:item_id>/create-task",
    methods=["POST"],
)
def create_lifecycle_alert_task(space_id: uuid.UUID, item_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")
    require_module_enabled(space_id, "tasks", session=session)
    require_any_module_enabled(
        space_id, ("inventory", "food"), primary_module="inventory", session=session
    )

    target_item = session.execute(
        select(Item).where(Item.id == item_id, Item.space_id == space_id)
    ).scalar_one_or_none()
    if target_item is not None:
        require_module_enabled(space_id, module_for_item_domain(target_item.domain), session=session)

    from app.schemas.common import parse_optional_json_object

    try:
        data = parse_optional_json_object(request)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    try:
        payload = CreateLifecycleTaskRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = create_task_from_lifecycle_alert(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            item_id=item_id,
            alert_type=payload.alert_type,
        )
        session.commit()
        return jsonify(out), 201 if out.get("created_new") else 200
    except LifecycleNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except LifecycleValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
