from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from app.core.authorization import authorize_space_access
from app.database import get_db_session
from app.schemas.memberships import (
    SpaceMembershipGrantInput,
    SpaceMembershipRevokeInput,
    SpaceMembershipRoleUpdateInput,
)
from app.services.membership_service import (
    MembershipConflictError,
    MembershipNotFoundError,
    MembershipValidationError,
    change_membership_role,
    grant_space_membership,
    list_space_memberships,
    revoke_space_membership,
    serialize_space_membership,
)

memberships_bp = Blueprint("memberships", __name__)


@memberships_bp.route("/api/spaces/<uuid:space_id>/memberships", methods=["GET"])
def get_space_memberships(space_id: uuid.UUID):
    """OWNER-only listing of Space memberships (`PPL-022`, `OD-08`)."""
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:admin")

    include_revoked = request.args.get("include_revoked", "false").strip().lower() in ("1", "true", "yes")
    result = list_space_memberships(session, space_id, include_revoked=include_revoked)
    return jsonify(result.model_dump(mode="json")), 200


@memberships_bp.route("/api/spaces/<uuid:space_id>/memberships", methods=["POST"])
def create_space_membership(space_id: uuid.UUID):
    """OWNER-only grant of Space access to a verified external subject (`PPL-022`)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400
    try:
        payload = SpaceMembershipGrantInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        membership = grant_space_membership(session, space_id, user.id, payload)
        out = serialize_space_membership(session, membership)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 201
    except MembershipNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except MembershipConflictError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except MembershipValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@memberships_bp.route("/api/spaces/<uuid:space_id>/memberships/<uuid:membership_id>", methods=["PATCH"])
def patch_space_membership_role(space_id: uuid.UUID, membership_id: uuid.UUID):
    """OWNER-only role update with serialized last-OWNER guard (`PPL-022`, `PPL-044`)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400
    try:
        payload = SpaceMembershipRoleUpdateInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        membership = change_membership_role(session, space_id, user.id, membership_id, payload)
        out = serialize_space_membership(session, membership)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except MembershipNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except MembershipConflictError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except MembershipValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@memberships_bp.route("/api/spaces/<uuid:space_id>/memberships/<uuid:membership_id>/revoke", methods=["POST"])
def revoke_membership(space_id: uuid.UUID, membership_id: uuid.UUID):
    """OWNER-only access revocation with last-OWNER guard and profile outcome (`OD-04`, `PPL-044`)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    from app.schemas.common import parse_optional_json_object

    try:
        data = parse_optional_json_object(request)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    try:
        payload = SpaceMembershipRevokeInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        membership = revoke_space_membership(session, space_id, user.id, membership_id, payload)
        out = serialize_space_membership(session, membership)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except MembershipNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except MembershipConflictError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except MembershipValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
