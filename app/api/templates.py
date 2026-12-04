from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.authorization import authorize_space_access
from app.core.module_registry import (
    get_enabled_item_domains,
    module_for_item_domain,
    require_any_module_enabled,
    require_module_enabled,
)
from app.database import get_db_session
from app.models.inventory import ItemTemplate, VALID_ITEM_DOMAINS
from app.schemas.inventory import ItemTemplateCreate, ItemTemplateUpdate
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

    if domain and domain.strip() and domain.strip().upper() in VALID_ITEM_DOMAINS:
        require_module_enabled(space_id, module_for_item_domain(domain), session=session)
    else:
        require_any_module_enabled(
            space_id, ("inventory", "food"), primary_module="inventory", session=session
        )

    enabled_domains = get_enabled_item_domains(session, space_id)
    items = svc_list_templates(
        session=session,
        space_id=space_id,
        q=q,
        domain=domain,
        category=category,
    )
    items = [t for t in items if t.domain in enabled_domains]
    return jsonify([t.model_dump(mode="json") for t in items]), 200


@templates_bp.route("/api/spaces/<uuid:space_id>/item-templates", methods=["POST"])
def create_template(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")
    require_any_module_enabled(
        space_id, ("inventory", "food"), primary_module="inventory", session=session
    )

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = ItemTemplateCreate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    require_module_enabled(space_id, module_for_item_domain(payload.domain), session=session)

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
    require_any_module_enabled(
        space_id, ("inventory", "food"), primary_module="inventory", session=session
    )

    existing_tpl = session.execute(
        select(ItemTemplate).where(ItemTemplate.id == template_id, ItemTemplate.space_id == space_id)
    ).scalar_one_or_none()
    if existing_tpl is not None:
        require_module_enabled(space_id, module_for_item_domain(existing_tpl.domain), session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        patch = ItemTemplateUpdate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    if patch.domain is not None:
        require_module_enabled(space_id, module_for_item_domain(patch.domain), session=session)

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
    require_any_module_enabled(
        space_id, ("inventory", "food"), primary_module="inventory", session=session
    )

    existing_tpl = session.execute(
        select(ItemTemplate).where(ItemTemplate.id == template_id, ItemTemplate.space_id == space_id)
    ).scalar_one_or_none()
    if existing_tpl is not None:
        require_module_enabled(space_id, module_for_item_domain(existing_tpl.domain), session=session)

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
    require_any_module_enabled(
        space_id, ("inventory", "food"), primary_module="inventory", session=session
    )

    data = request.get_json(silent=True) or {}
    domain = data.get("domain") or request.args.get("domain")
    if domain and str(domain).strip().upper() in VALID_ITEM_DOMAINS:
        require_module_enabled(space_id, module_for_item_domain(str(domain)), session=session)
    enabled_domains = get_enabled_item_domains(session, space_id)

    try:
        out = svc_seed_templates(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            domain=domain,
            allowed_domains=enabled_domains,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except Exception:
        session.rollback()
        raise
