from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.api.auth import authorize_space_access
from app.database import get_db_session
from app.schemas import ItemTemplateCreate, ItemTemplateUpdate
from app.services.template_service import (
    TemplateConflictError,
    TemplateNotFoundError,
    TemplateValidationError,
    create_item_template as svc_create_template,
    delete_item_template as svc_delete_template,
    list_item_templates as svc_list_templates,
    seed_default_item_templates as svc_seed_templates,
    update_item_template as svc_update_template,
)

templates_bp = Blueprint("templates", __name__)


@templates_bp.route("/api/spaces/<uuid:space_id>/item-templates", methods=["GET"])
def list_templates(space_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")

    q = request.args.get("q")
    domain = request.args.get("domain")
    category = request.args.get("category")
    items = svc_list_templates(
        session=session,
        space_id=space_id,
        q=q,
        domain=domain,
        category=category,
    )
    return jsonify([t.model_dump(mode="json") for t in items]), 200


@templates_bp.route("/api/spaces/<uuid:space_id>/item-templates", methods=["POST"])
def create_template(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = ItemTemplateCreate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = svc_create_template(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 201
    except TemplateConflictError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except TemplateValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        if "uq_space_item_template_name" in err_msg or "unique" in err_msg.lower():
            return jsonify({"error": "Template with that name already exists in this space"}), 409
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@templates_bp.route("/api/spaces/<uuid:space_id>/item-templates/<uuid:template_id>", methods=["PATCH"])
def update_template(space_id: uuid.UUID, template_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        patch = ItemTemplateUpdate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = svc_update_template(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            template_id=template_id,
            patch=patch,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except TemplateNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TemplateConflictError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except TemplateValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except IntegrityError as exc:
        session.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        if "uq_space_item_template_name" in err_msg or "unique" in err_msg.lower():
            return jsonify({"error": "Template with that name already exists in this space"}), 409
        return jsonify({"error": "Database integrity violation", "details": err_msg}), 400
    except Exception:
        session.rollback()
        raise


@templates_bp.route("/api/spaces/<uuid:space_id>/item-templates/<uuid:template_id>", methods=["DELETE"])
def delete_template(space_id: uuid.UUID, template_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    try:
        svc_delete_template(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            template_id=template_id,
        )
        session.commit()
        return jsonify({"status": "deleted", "template_id": str(template_id)}), 200
    except TemplateNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except Exception:
        session.rollback()
        raise


@templates_bp.route("/api/spaces/<uuid:space_id>/item-templates/seed", methods=["POST"])
def seed_templates(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    data = request.get_json(silent=True) or {}
    domain = data.get("domain") or request.args.get("domain")

    try:
        out = svc_seed_templates(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            domain=domain,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except Exception:
        session.rollback()
        raise
