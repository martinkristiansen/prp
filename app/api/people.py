from __future__ import annotations

import uuid
from flask import Blueprint, jsonify, request

from app.core.authorization import authorize_space_access
from app.database import get_db_session
from app.services.people_service import list_space_people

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
