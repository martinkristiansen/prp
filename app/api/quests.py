from __future__ import annotations

import uuid

from flask import Blueprint, jsonify

from app.core.authorization import authorize_space_access
from app.core.module_registry import (
    ModuleDisabledError,
    abort_module_disabled,
    register_blueprint_module_guard,
)
from app.database import get_db_session
from app.services.quest_service import (
    QuestAlreadyClaimedError,
    QuestNotEligibleError,
    QuestNotFoundError,
    claim_quest,
    get_quests_overview,
)

quests_bp = Blueprint("quests", __name__)
register_blueprint_module_guard(quests_bp, "tasks")


@quests_bp.route("/api/spaces/<uuid:space_id>/quests", methods=["GET"])
def list_space_quests(space_id: uuid.UUID):
    """
    Get live Data Quality Quests progress for the active Space (PRP-CAP-022).
    Requires 'space:read' capability.
    """
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")
    overview = get_quests_overview(session, space_id)
    return jsonify(overview.model_dump(mode="json")), 200


@quests_bp.route("/api/spaces/<uuid:space_id>/quests/<string:quest_key>/claim", methods=["POST"])
def claim_space_quest(space_id: uuid.UUID, quest_key: str):
    """
    Idempotently claim a completed Data Quality Quest milestone in the Space.
    Awards points via append-only RewardLedger and emits DATA_QUALITY_QUEST_COMPLETED.
    Requires 'space:write' capability.
    """
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")
    try:
        res = claim_quest(session, space_id, user.id, quest_key)
        session.commit()
        return jsonify(res), 200
    except ModuleDisabledError as exc:
        session.rollback()
        abort_module_disabled(space_id, exc.module_key)
    except QuestNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except QuestAlreadyClaimedError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 409
    except QuestNotEligibleError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
