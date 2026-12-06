import logging
import uuid
from flask import Blueprint, request, jsonify
from sqlalchemy import select

logger = logging.getLogger(__name__)
from app.database import get_db_session
from app.models.inventory import Container
from app.core.authorization import authorize_space_access
from app.core.module_registry import require_module_enabled
from app.services.ha_importer import (
    import_from_homeassistant,
    HomeAssistantImportError,
    HomeAssistantValidationError,
    redact_token,
)

integrations_bp = Blueprint("integrations", __name__)


@integrations_bp.route("/api/spaces/<uuid:space_id>/integrations/homeassistant/import", methods=["POST"])
@integrations_bp.route("/api/spaces/<uuid:space_id>/integrations/homeassistant/preview", methods=["POST"])
def import_homeassistant(space_id: uuid.UUID):
    """
    Triggers the Home Assistant bootstrap/import process for a specific space.
    Imports HA Areas as Location Containers and HA Devices as Items.
    Supports preview/dry-run mode via 'preview' or 'dry_run' parameters.
    Requires 'space:import' capability (OWNER role).
    """
    session = get_db_session()

    # Enforce space existence, membership, 'space:import' capability, and integrations + inventory modules
    user, _ = authorize_space_access(
        session,
        space_id,
        required_capability="space:import",
        required_module="integrations",
    )
    require_module_enabled(space_id, "inventory", session=session)

    # RISK-002 / DEC-007: Strictly require explicit per-request ha_url + ha_token (zero global env-var fallback)
    raw_body = request.get_data(cache=True, as_text=True)
    if not raw_body or not raw_body.strip():
        return jsonify({
            "error": "Missing Home Assistant configuration. Provide both 'ha_url' and 'ha_token' in the request payload."
        }), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON payload: expected a JSON object."}), 400

    ha_url = data.get("ha_url")
    ha_token = data.get("ha_token")

    if not isinstance(ha_url, str) or not ha_url.strip() or not isinstance(ha_token, str) or not ha_token.strip():
        return jsonify({
            "error": "Missing Home Assistant configuration. Provide both 'ha_url' and 'ha_token' in the request payload."
        }), 400
    ha_url = ha_url.strip()
    ha_token = ha_token.strip()

    # Determine if preview/dry-run mode is requested
    is_preview_route = request.path.endswith("/preview")
    dry_run = bool(
        is_preview_route or
        data.get("dry_run") or
        data.get("preview") or
        request.args.get("dry_run") == "true" or
        request.args.get("preview") == "true"
    )

    parent_container_id = None
    if "parent_container_id" in data and data["parent_container_id"]:
        try:
            parent_container_id = uuid.UUID(str(data["parent_container_id"]))
        except (ValueError, TypeError):
            return jsonify({"error": "Invalid parent_container_id UUID format"}), 400

        # Verify parent container belongs to this space
        parent = session.execute(
            select(Container.id).where(
                Container.id == parent_container_id,
                Container.space_id == space_id
            )
        ).scalar_one_or_none()
        if not parent:
            return jsonify({"error": "parent_container_id not found in this space"}), 400

    try:
        summary = import_from_homeassistant(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            ha_url=ha_url,
            ha_token=ha_token,
            parent_container_id=parent_container_id,
            dry_run=dry_run,
        )
        if dry_run:
            session.rollback()
        else:
            session.commit()
        return jsonify(summary), 200

    except HomeAssistantValidationError as err:
        session.rollback()
        safe_msg = redact_token(str(err), ha_token)
        return jsonify({"error": safe_msg}), 400
    except HomeAssistantImportError as err:
        session.rollback()
        safe_msg = redact_token(str(err), ha_token)
        return jsonify({"error": safe_msg}), 502
    except Exception as err:
        session.rollback()
        safe_msg = redact_token(str(err), ha_token)
        logger.exception("Unhandled Home Assistant import error: %s", safe_msg)
        return jsonify({"error": "Home Assistant import failed due to an internal error"}), 500
