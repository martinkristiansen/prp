from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from app.api.auth import authorize_space_access
from app.database import get_db_session
from app.schemas import CreateLifecycleTaskRequest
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
            domain=domain,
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

    data = request.get_json(silent=True) or {}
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
