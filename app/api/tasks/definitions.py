from __future__ import annotations

import json
import uuid
from datetime import datetime

from flask import jsonify, request
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.tasks.common import (
    _filter_matching_definition_ids,
    _load_space_lookup_maps,
    _parse_context_filter_args,
    _resolve_space_id,
    _serialize_definition,
    _serialize_followup_rule,
    _serialize_instance,
    tasks_bp,
)
from app.core.authorization import authorize_space_access
from app.core.module_registry import require_module_enabled
from app.database import get_db_session
from app.models.tasks import TaskDefinition
from app.schemas.tasks import (
    TaskDefinitionCreate,
    TaskDefinitionUpdate,
    TaskFollowUpRuleCreate,
)
from app.services.task_seed_service import seed_household_tasks
from app.services.tasks import (
    TaskCycleValidationError,
    TaskNotFoundError,
    TaskValidationError,
    add_follow_up_rule,
    create_task_definition,
    create_task_instance,
    update_task_definition,
)


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/definitions", methods=["GET"])
@tasks_bp.route("/api/tasks/definitions", methods=["GET"])
def list_task_definitions(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    authorize_space_access(session, target_space_id, required_capability="space:read")
    require_module_enabled(target_space_id, "tasks", session=session)

    try:
        target_container_id, target_asset_id, include_subcontainers = _parse_context_filter_args()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    category = request.args.get("category", "").strip()
    knowledge_status = request.args.get("knowledge_status", "").strip().upper()
    include_archived = request.args.get("include_archived", "false").lower() in ("1", "true", "yes")
    q = request.args.get("q", "").strip().lower()

    stmt = (
        select(TaskDefinition)
        .options(
            selectinload(TaskDefinition.recurrence_rule),
            selectinload(TaskDefinition.resource_requirements),
            selectinload(TaskDefinition.follow_up_rules),
        )
        .where(TaskDefinition.space_id == target_space_id)
    )
    if not include_archived:
        stmt = stmt.where(TaskDefinition.is_archived == False)  # noqa: E712
    if category:
        stmt = stmt.where(TaskDefinition.category == category)
    if knowledge_status:
        stmt = stmt.where(TaskDefinition.knowledge_status == knowledge_status)

    stmt = stmt.order_by(TaskDefinition.category, TaskDefinition.title)
    defs = session.execute(stmt).scalars().all()

    if q:
        defs = [
            d
            for d in defs
            if q in d.title.lower()
            or (d.summary and q in d.summary.lower())
            or (d.category and q in d.category.lower())
        ]

    all_defs_map, items_map, containers_map, _ = _load_space_lookup_maps(
        session, target_space_id, include_users=False
    )

    if target_container_id is not None or target_asset_id is not None:
        matching_def_ids = _filter_matching_definition_ids(
            all_defs_map,
            items_map,
            containers_map,
            container_id=target_container_id,
            asset_id=target_asset_id,
            include_subcontainers=include_subcontainers,
        )
        defs = [d for d in defs if d.id in matching_def_ids]

    return jsonify(
        [
            _serialize_definition(session, target_space_id, d, all_defs_map, items_map, containers_map)
            for d in defs
        ]
    ), 200


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/definitions", methods=["POST"])
@tasks_bp.route("/api/tasks/definitions", methods=["POST"])
def create_definition_endpoint(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = TaskDefinitionCreate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        task_def, immediate_inst = create_task_definition(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            payload=payload,
        )
        session.commit()
        session.refresh(task_def)
        defs_map, items_map, containers_map, users_map = _load_space_lookup_maps(
            session, target_space_id, include_users=True
        )
        out = _serialize_definition(
            session, target_space_id, task_def, defs_map, items_map, containers_map
        )
        out["immediate_instance"] = (
            _serialize_instance(
                session,
                target_space_id,
                immediate_inst,
                defs_map,
                items_map,
                containers_map,
                users_map,
            )
            if immediate_inst
            else None
        )
        return jsonify(out), 201
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/definitions/<uuid:task_def_id>", methods=["GET"])
@tasks_bp.route("/api/tasks/definitions/<uuid:task_def_id>", methods=["GET"])
def get_task_definition(task_def_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    authorize_space_access(session, target_space_id, required_capability="space:read")
    require_module_enabled(target_space_id, "tasks", session=session)

    task_def = session.execute(
        select(TaskDefinition)
        .options(
            selectinload(TaskDefinition.recurrence_rule),
            selectinload(TaskDefinition.resource_requirements),
            selectinload(TaskDefinition.follow_up_rules),
        )
        .where(TaskDefinition.id == task_def_id, TaskDefinition.space_id == target_space_id)
    ).scalar_one_or_none()
    if not task_def:
        return jsonify({"error": "TaskDefinition not found in this space"}), 404

    return jsonify(_serialize_definition(session, target_space_id, task_def)), 200


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/definitions/<uuid:task_def_id>", methods=["PATCH"])
@tasks_bp.route("/api/tasks/definitions/<uuid:task_def_id>", methods=["PATCH"])
def patch_task_definition(task_def_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = TaskDefinitionUpdate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        task_def = update_task_definition(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            task_def_id=task_def_id,
            payload=payload,
        )
        session.commit()
        session.refresh(task_def)
        return jsonify(_serialize_definition(session, target_space_id, task_def)), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/definitions/<uuid:task_def_id>/follow-ups", methods=["POST"])
@tasks_bp.route("/api/tasks/definitions/<uuid:task_def_id>/follow-ups", methods=["POST"])
def add_follow_up_rule_endpoint(task_def_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = TaskFollowUpRuleCreate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        rule = add_follow_up_rule(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            source_task_def_id=task_def_id,
            target_task_def_id=payload.target_task_def_id,
            trigger_status=payload.trigger_status,
            delay_minutes=payload.delay_minutes,
            due_window_minutes=payload.due_window_minutes,
            assignment_mode=payload.assignment_mode,
            is_optional=payload.is_optional,
            sort_order=payload.sort_order,
        )
        session.commit()
        defs_map = {
            d.id: d
            for d in session.execute(select(TaskDefinition).where(TaskDefinition.space_id == target_space_id)).scalars().all()
        }
        return jsonify(_serialize_followup_rule(rule, defs_map)), 201
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except (TaskCycleValidationError, TaskValidationError) as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/definitions/<uuid:task_def_id>/trigger", methods=["POST"])
@tasks_bp.route("/api/tasks/definitions/<uuid:task_def_id>/trigger", methods=["POST"])
def trigger_task_instance_endpoint(task_def_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    task_def = session.execute(
        select(TaskDefinition).where(TaskDefinition.id == task_def_id, TaskDefinition.space_id == target_space_id)
    ).scalar_one_or_none()
    if not task_def:
        return jsonify({"error": "TaskDefinition not found in this space"}), 404

    data = request.get_json(silent=True) or {}
    due_at: datetime | None = None
    assigned_to: uuid.UUID | None = None
    assigned_profile_id: uuid.UUID | None = None

    if data.get("due_at"):
        try:
            due_at = datetime.fromisoformat(str(data["due_at"]).replace("Z", "+00:00"))
        except ValueError:
            return jsonify({"error": "Invalid due_at ISO datetime"}), 400
    if data.get("assigned_to"):
        try:
            assigned_to = uuid.UUID(str(data["assigned_to"]))
        except ValueError:
            return jsonify({"error": "Invalid assigned_to UUID"}), 400
    if data.get("assigned_profile_id"):
        try:
            assigned_profile_id = uuid.UUID(str(data["assigned_profile_id"]))
        except ValueError:
            return jsonify({"error": "Invalid assigned_profile_id UUID"}), 400

    try:
        inst = create_task_instance(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            task_def=task_def,
            assigned_to=assigned_to,
            assigned_profile_id=assigned_profile_id,
            use_default_assignment=(assigned_to is None and assigned_profile_id is None),
            status="OPEN",
            due_at=due_at,
        )
        session.commit()
        return jsonify(_serialize_instance(session, target_space_id, inst)), 201
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/seed", methods=["POST"])
@tasks_bp.route("/api/tasks/seed", methods=["POST"])
def seed_tasks_endpoint(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True) or {}
    spawn_instances = bool(data.get("spawn_initial_instances", True))

    try:
        stats = seed_household_tasks(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            spawn_initial_instances=spawn_instances,
        )
        session.commit()
        return jsonify(stats), 200
    except Exception:
        session.rollback()
        raise
