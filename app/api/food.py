from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from app.core.authorization import authorize_space_access
from app.database import get_db_session
from app.schemas.food import (
    FoodConsumeRequest,
    FoodOpenRequest,
    FoodPrecisionUpdateRequest,
    FoodWasteRequest,
)
from app.services.food_service import (
    FoodNotFoundError,
    FoodValidationError,
    bootstrap_kitchen_locations,
    consume_food,
    get_food_overview,
    mark_food_opened,
    register_food_waste,
    update_food_precision,
)

food_bp = Blueprint("food", __name__)


@food_bp.route("/api/spaces/<uuid:space_id>/food/overview", methods=["GET"])
def food_overview(space_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read", required_module="food")

    q = request.args.get("q")
    category = request.args.get("category")
    include_inactive = request.args.get("include_inactive", "").strip().lower() in ("1", "true", "yes")
    loc_raw = request.args.get("location_id")
    location_id: uuid.UUID | None = None
    if loc_raw and loc_raw.strip():
        try:
            location_id = uuid.UUID(loc_raw.strip())
        except ValueError:
            return jsonify({"error": "Invalid location_id UUID"}), 400

    res = get_food_overview(
        session=session,
        space_id=space_id,
        q=q,
        location_id=location_id,
        category=category,
        include_inactive=include_inactive,
    )
    return jsonify(res.model_dump(mode="json")), 200


@food_bp.route("/api/spaces/<uuid:space_id>/food/consume", methods=["POST"])
def food_consume(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = FoodConsumeRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = consume_food(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except FoodNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except FoodValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@food_bp.route("/api/spaces/<uuid:space_id>/food/items/<uuid:item_id>/waste", methods=["POST"])
def food_waste(space_id: uuid.UUID, item_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True) or {}
    try:
        payload = FoodWasteRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = register_food_waste(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            item_id=item_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out), 200
    except FoodNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except FoodValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@food_bp.route("/api/spaces/<uuid:space_id>/food/items/<uuid:item_id>/open", methods=["POST"])
def food_open(space_id: uuid.UUID, item_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True) or {}
    try:
        payload = FoodOpenRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = mark_food_opened(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            item_id=item_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out), 200
    except FoodNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except FoodValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@food_bp.route("/api/spaces/<uuid:space_id>/food/items/<uuid:item_id>/precision", methods=["POST"])
def food_precision(space_id: uuid.UUID, item_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = FoodPrecisionUpdateRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = update_food_precision(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            item_id=item_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out), 200
    except FoodNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except FoodValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@food_bp.route("/api/spaces/<uuid:space_id>/food/bootstrap-locations", methods=["POST"])
def food_bootstrap_locations(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True) or {}
    seed_tpls = bool(data.get("seed_food_templates", True))

    try:
        out = bootstrap_kitchen_locations(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            seed_food_templates=seed_tpls,
        )
        session.commit()
        return jsonify(out), 200
    except Exception:
        session.rollback()
        raise
