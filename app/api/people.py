from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.authorization import authorize_space_access
from app.database import get_db_session
from app.models.identity import MemberProfile
from app.schemas.memberships import MemberProfileLinkInput
from app.schemas.people import MemberProfileCreateInput, MemberProfileUpdateInput
from app.services.people_service import (
    PeopleConflictError,
    PeopleNotFoundError,
    PeoplePermissionError,
    PeopleValidationError,
    archive_member_profile,
    create_member_profile,
    link_member_profile,
    list_space_people,
    restore_member_profile,
    serialize_member_profile,
    unlink_member_profile,
    update_member_profile,
)
from app.services.privacy_service import (
    AccountDeletionConflictError,
    erase_member_profile,
    export_member_profile_data,
)

people_bp = Blueprint("people", __name__)


@people_bp.route("/api/spaces/<uuid:space_id>/people", methods=["GET"])
def get_space_people_directory(space_id: uuid.UUID):
    """
    Core platform People directory (`PPL-021`, `OD-08`).
    Always available (part of CORE_PLATFORM_MODULES) even when optional modules such as `tasks` are disabled.
    Never exposes `email` or `subject_id`.
    """
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")

    include_inactive = request.args.get("include_inactive", "false").strip().lower() in ("1", "true", "yes")
    directory = list_space_people(session, space_id, include_inactive=include_inactive)
    return jsonify(directory.model_dump(mode="json")), 200


@people_bp.route("/api/spaces/<uuid:space_id>/people", methods=["POST"])
def create_space_person(space_id: uuid.UUID):
    """Create a passive RESIDENT (OWNER only) or temporary GUEST (OWNER/MEMBER) profile (`OD-01`)."""
    session = get_db_session()
    user, role = authorize_space_access(session, space_id, required_capability="space:write")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400
    try:
        payload = MemberProfileCreateInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        profile = create_member_profile(session, space_id, user.id, role.name, payload)
        out = serialize_member_profile(session, profile)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 201
    except PeoplePermissionError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 403
    except PeopleValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@people_bp.route("/api/spaces/<uuid:space_id>/people/<uuid:profile_id>", methods=["PATCH"])
def patch_space_person(space_id: uuid.UUID, profile_id: uuid.UUID):
    """Update a MemberProfile (OWNER or linked self)."""
    session = get_db_session()
    user, role = authorize_space_access(session, space_id, required_capability="space:write")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400
    try:
        payload = MemberProfileUpdateInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        profile = update_member_profile(session, space_id, user.id, role.name, profile_id, payload)
        out = serialize_member_profile(session, profile)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except PeopleNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except PeoplePermissionError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 403
    except PeopleValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@people_bp.route("/api/spaces/<uuid:space_id>/people/<uuid:profile_id>/archive", methods=["POST"])
def archive_space_person(space_id: uuid.UUID, profile_id: uuid.UUID):
    """Reversibly archive a MemberProfile (OWNER only, `PPL-041`)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    try:
        profile = archive_member_profile(session, space_id, user.id, profile_id)
        out = serialize_member_profile(session, profile)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except PeopleNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except PeopleValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@people_bp.route("/api/spaces/<uuid:space_id>/people/<uuid:profile_id>/restore", methods=["POST"])
def restore_space_person(space_id: uuid.UUID, profile_id: uuid.UUID):
    """Restore an archived MemberProfile (OWNER only, `PPL-041`)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    try:
        profile = restore_member_profile(session, space_id, user.id, profile_id)
        out = serialize_member_profile(session, profile)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except PeopleNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except PeopleValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@people_bp.route("/api/spaces/<uuid:space_id>/people/<uuid:profile_id>/erase", methods=["POST"])
def erase_space_person(space_id: uuid.UUID, profile_id: uuid.UUID):
    """Irreversibly erase Space-local PII on a MemberProfile (OWNER or linked self, including VIEWER, `PPL-042`, `DEC-003`)."""
    session = get_db_session()
    user, role = authorize_space_access(session, space_id, required_capability="space:read")

    target = session.execute(
        select(MemberProfile).where(
            MemberProfile.id == profile_id,
            MemberProfile.space_id == space_id,
        )
    ).scalar_one_or_none()
    if target is None:
        return jsonify({"error": f"MemberProfile '{profile_id}' not found in this space"}), 404
    if role.name != "OWNER" and target.membership_id != user.id:
        return jsonify({"error": "Forbidden: Only Space OWNER or the profile owner may erase this profile"}), 403

    try:
        profile = erase_member_profile(session, space_id, user.id, profile_id)
        out = serialize_member_profile(session, profile)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except AccountDeletionConflictError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except LookupError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@people_bp.route("/api/spaces/<uuid:space_id>/people/<uuid:profile_id>/export", methods=["GET"])
def export_space_person(space_id: uuid.UUID, profile_id: uuid.UUID):
    """Self-service JSON export for a single MemberProfile (OWNER or linked self, `PPL-042`)."""
    session = get_db_session()
    user, role = authorize_space_access(session, space_id, required_capability="space:read")

    target = session.execute(
        select(MemberProfile).where(
            MemberProfile.id == profile_id,
            MemberProfile.space_id == space_id,
        )
    ).scalar_one_or_none()
    if target is None:
        return jsonify({"error": f"MemberProfile '{profile_id}' not found in this space"}), 404
    if role.name != "OWNER" and target.membership_id != user.id:
        return jsonify({"error": "Forbidden: Only Space OWNER or the profile owner may export this profile"}), 403

    data = export_member_profile_data(session, space_id, profile_id)
    return jsonify(data), 200


@people_bp.route("/api/spaces/<uuid:space_id>/people/<uuid:profile_id>/link", methods=["POST"])
def link_space_person(space_id: uuid.UUID, profile_id: uuid.UUID):
    """OWNER-only verified linking of a passive MemberProfile to an active SpaceMembership (`PPL-040`, `OD-18`)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400
    try:
        payload = MemberProfileLinkInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        profile = link_member_profile(session, space_id, user.id, profile_id, payload.membership_id)
        out = serialize_member_profile(session, profile)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except PeopleNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except PeopleConflictError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except IntegrityError:
        session.rollback()
        return jsonify({"error": "Conflict: MemberProfile or SpaceMembership linking invariant violated"}), 409
    except PeopleValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@people_bp.route("/api/spaces/<uuid:space_id>/people/<uuid:profile_id>/unlink", methods=["POST"])
def unlink_space_person(space_id: uuid.UUID, profile_id: uuid.UUID):
    """OWNER-only unlinking of a MemberProfile from its SpaceMembership (`PPL-045`, `OD-18`)."""
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:admin")

    try:
        profile = unlink_member_profile(session, space_id, user.id, profile_id)
        out = serialize_member_profile(session, profile)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except PeopleNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except PeopleValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
