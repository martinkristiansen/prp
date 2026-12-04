from __future__ import annotations

import os
import uuid
from flask import Blueprint, jsonify, request

from app.core.auth import get_actor_id, get_current_actor
from app.core.authorization import ROLE_CAPABILITIES, authorize_space_access
from app.core.module_registry import list_enabled_module_keys

auth_bp = Blueprint("auth", __name__)

__all__ = [
    "auth_bp",
    "ROLE_CAPABILITIES",
    "authorize_space_access",
    "get_current_actor",
    "get_actor_id",
]


@auth_bp.route("/api/auth/me", methods=["GET"])
def get_current_user_info():
    """
    Returns current authenticated actor identity and verified role.
    """
    from app.database import get_db_session

    session = get_db_session()

    space_id_str = request.args.get("space_id") or os.getenv(
        "DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111"
    )
    try:
        space_id = uuid.UUID(space_id_str)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    user, role = authorize_space_access(session, space_id, required_capability="space:read")
    return jsonify(
        {
            "actor_id": str(user.id),
            "email": user.email,
            "subject_id": user.subject_id,
            "role": role.name,
            "space_id": str(user.space_id),
            "capabilities": list(ROLE_CAPABILITIES.get(role.name, set())),
            "enabled_modules": list_enabled_module_keys(session, space_id),
        }
    ), 200
