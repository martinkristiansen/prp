from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.core.authorization import authorize_space_access
from app.core.module_registry import ModuleDisabledError, abort_module_disabled
from app.database import get_db_session
from app.schemas.procurement import (
    CompleteTripRequest,
    ProcurementItemCreate,
    ProcurementItemUpdate,
    ReceiveProcurementItemRequest,
)
from app.services.inventory_service import InventoryNotFoundError, InventoryValidationError
from app.services.procurement_service import (
    ProcurementNotFoundError,
    ProcurementValidationError,
    complete_shopping_trip as svc_complete_trip,
    create_procurement_item as svc_create_item,
    list_procurement_items as svc_list_items,
    list_shopping_trips as svc_list_trips,
    receive_procurement_item as svc_receive_item,
    update_procurement_item as svc_update_item,
)

procurement_bp = Blueprint("procurement", __name__)


@procurement_bp.route("/api/spaces/<uuid:space_id>/procurement", methods=["GET"])
def list_procurement(space_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read", required_module="procurement")

    status = request.args.get("status")
    active_only = request.args.get("active_only", "").lower() in ("1", "true", "yes")
    category = request.args.get("category")
    source = request.args.get("source")

    out = svc_list_items(
        session=session,
        space_id=space_id,
        status=status,
        active_only=active_only,
        category=category,
        source=source,
    )
    return jsonify(out.model_dump(mode="json")), 200


@procurement_bp.route("/api/spaces/<uuid:space_id>/procurement", methods=["POST"])
def create_procurement(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="procurement")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = ProcurementItemCreate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = svc_create_item(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 201
    except ProcurementValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@procurement_bp.route("/api/spaces/<uuid:space_id>/procurement/<uuid:item_id>", methods=["PATCH"])
def update_procurement(space_id: uuid.UUID, item_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="procurement")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        patch = ProcurementItemUpdate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = svc_update_item(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            item_id=item_id,
            patch=patch,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except ProcurementNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except ProcurementValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@procurement_bp.route("/api/spaces/<uuid:space_id>/procurement/complete-trip", methods=["POST"])
def complete_trip(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="procurement")

    data = request.get_json(silent=True)
    if data is None:
        data = {}

    try:
        payload = CompleteTripRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = svc_complete_trip(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except ModuleDisabledError as exc:
        session.rollback()
        abort_module_disabled(exc.space_id, exc.module_key)
    except (ProcurementNotFoundError, InventoryNotFoundError) as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except (ProcurementValidationError, InventoryValidationError) as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@procurement_bp.route("/api/spaces/<uuid:space_id>/procurement/<uuid:item_id>/receive", methods=["POST"])
def receive_procurement(space_id: uuid.UUID, item_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="procurement")

    data = request.get_json(silent=True)
    if data is None:
        data = {}

    try:
        payload = ReceiveProcurementItemRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = svc_receive_item(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            item_id=item_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except ModuleDisabledError as exc:
        session.rollback()
        abort_module_disabled(exc.space_id, exc.module_key)
    except (ProcurementNotFoundError, InventoryNotFoundError) as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except (ProcurementValidationError, InventoryValidationError) as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@procurement_bp.route("/api/spaces/<uuid:space_id>/procurement/trips", methods=["GET"])
def list_trips(space_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read", required_module="procurement")

    try:
        limit = int(request.args.get("limit", 20))
        if limit < 1 or limit > 100:
            return jsonify({"error": "limit must be between 1 and 100"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid limit parameter"}), 400

    trips = svc_list_trips(session=session, space_id=space_id, limit=limit)
    return jsonify([t.model_dump(mode="json") for t in trips]), 200
