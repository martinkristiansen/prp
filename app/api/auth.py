from __future__ import annotations

import os
import uuid
from flask import Blueprint, g, jsonify, request

from app.core.auth import get_actor_id, get_current_actor, require_current_account
from app.core.authorization import ROLE_CAPABILITIES, authorize_space_access
from app.core.module_registry import list_enabled_module_keys
from app.services.identity_service import derive_default_display_name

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
    membership = getattr(g, "current_membership", None)
    account = getattr(g, "current_account", None)
    profile = getattr(g, "current_profile", None)
    if profile is not None and profile.status == "ERASED":
        display_name = None
    elif profile is not None and profile.display_name:
        display_name = profile.display_name
    else:
        display_name = derive_default_display_name(user.email, fallback=role.name.title())
    return jsonify(
        {
            "actor_id": str(user.id),
            "membership_id": str(membership.id) if membership is not None else str(user.id),
            "user_account_id": str(account.id) if account is not None else None,
            "profile_id": str(profile.id) if profile is not None else None,
            "display_name": display_name,
            "email": user.email,
            "subject_id": user.subject_id,
            "role": role.name,
            "space_id": str(user.space_id),
            "capabilities": list(ROLE_CAPABILITIES.get(role.name, set())),
            "enabled_modules": list_enabled_module_keys(session, space_id),
        }
    ), 200


@auth_bp.route("/api/auth/account", methods=["DELETE"])
def delete_current_user_account():
    """
    Self-requested account deletion (`OD-05`, `BUG-012`).
    Global UserAccount lifecycle operation — does not require an active Space membership.
    Blocks with 409 Conflict if the caller is the sole active OWNER of any Space.
    """
    from pydantic import ValidationError
    from app.database import get_db_session
    from app.schemas.common import parse_optional_json_object
    from app.schemas.identity import AccountDeleteInput
    from app.services.privacy_service import AccountDeletionConflictError, delete_user_account

    session = get_db_session()
    account = require_current_account(session)

    try:
        raw_data = parse_optional_json_object(request)
        payload = AccountDeleteInput.model_validate(raw_data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except ValidationError as exc:
        return jsonify({"error": "Invalid account deletion payload", "details": exc.errors()}), 400
    erase_linked_profiles = payload.erase_linked_profiles

    try:
        result = delete_user_account(
            session,
            account.id,
            erase_linked_profiles=erase_linked_profiles,
        )
        session.commit()
        return jsonify(result), 200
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
