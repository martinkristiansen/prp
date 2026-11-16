from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from flask import Blueprint, jsonify, request
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.auth import authorize_space_access
from app.database import get_db_session
from app.models import (
    Container,
    Item,
    RewardLedger,
    TaskDefinition,
    TaskFollowUpRule,
    TaskInstance,
    TaskResourceRequirement,
    User,
)
from app.schemas import (
    KCSCompletionUpdates,
    MemberRewardBalanceOut,
    RewardLedgerOut,
    RewardRedeemInput,
    RewardSummaryOut,
    TaskDefinitionCreate,
    TaskDefinitionOut,
    TaskDefinitionUpdate,
    TaskFollowUpRuleCreate,
    TaskFollowUpRuleOut,
    TaskInstanceClaimInput,
    TaskInstanceCompleteInput,
    TaskInstanceOut,
    TaskInstanceSkipInput,
    TaskInstanceSnoozeInput,
    TaskResourceRequirementOut,
)
from app.services.task_seed_service import seed_household_tasks
from app.services.task_service import (
    TaskCycleValidationError,
    TaskNotFoundError,
    TaskValidationError,
    add_follow_up_rule,
    claim_task_instance,
    complete_task_instance,
    create_task_definition,
    create_task_instance,
    ensure_utc,
    get_member_reward_balance,
    promote_due_scheduled_instances,
    redeem_rewards,
    skip_task_instance,
    snooze_task_instance,
    update_task_definition,
)

tasks_bp = Blueprint("tasks", __name__)


def _resolve_space_id(space_id: uuid.UUID | None = None) -> uuid.UUID:
    if space_id is not None:
        return space_id
    raw = request.args.get("space_id")
    if not raw:
        body = request.get_json(silent=True)
        if isinstance(body, dict) and body.get("space_id"):
            raw = str(body["space_id"])
    if not raw:
        raw = os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111")
    return uuid.UUID(str(raw).strip())


def _serialize_resource_req(
    req: TaskResourceRequirement,
    items_by_id: dict[uuid.UUID, Item],
) -> dict[str, Any]:
    item = items_by_id.get(req.resource_id)
    out = TaskResourceRequirementOut(
        id=req.id,
        space_id=req.space_id,
        task_def_id=req.task_def_id,
        resource_id=req.resource_id,
        quantity_needed=Decimal(str(req.quantity_needed)).quantize(Decimal("0.01")),
        is_consumable=req.is_consumable,
        resource_name=item.name if item else None,
        available_quantity=(
            Decimal(str(item.quantity)).quantize(Decimal("0.01"))
            if item and item.quantity is not None
            else None
        ),
        unit=item.unit if item else None,
        status=item.status if item else None,
    )
    return out.model_dump(mode="json")


def _serialize_followup_rule(
    rule: TaskFollowUpRule,
    defs_by_id: dict[uuid.UUID, TaskDefinition],
) -> dict[str, Any]:
    target = defs_by_id.get(rule.target_task_def_id)
    out = TaskFollowUpRuleOut(
        id=rule.id,
        space_id=rule.space_id,
        source_task_def_id=rule.source_task_def_id,
        target_task_def_id=rule.target_task_def_id,
        target_task_title=target.title if target else None,
        trigger_status=rule.trigger_status,
        delay_minutes=rule.delay_minutes,
        due_window_minutes=rule.due_window_minutes,
        assignment_mode=rule.assignment_mode,
        is_optional=rule.is_optional,
        sort_order=rule.sort_order,
        created_at=rule.created_at,
    )
    return out.model_dump(mode="json")


def _load_space_lookup_maps(
    session,
    space_id: uuid.UUID,
    include_users: bool = False,
) -> tuple[
    dict[uuid.UUID, TaskDefinition],
    dict[uuid.UUID, Item],
    dict[uuid.UUID, Container],
    dict[uuid.UUID, User],
]:
    all_defs = (
        session.execute(
            select(TaskDefinition)
            .options(
                selectinload(TaskDefinition.recurrence_rule),
                selectinload(TaskDefinition.resource_requirements),
                selectinload(TaskDefinition.follow_up_rules),
            )
            .where(TaskDefinition.space_id == space_id)
        )
        .scalars()
        .all()
    )
    defs_by_id = {d.id: d for d in all_defs}
    items_by_id = {
        i.id: i
        for i in session.execute(select(Item).where(Item.space_id == space_id)).scalars().all()
    }
    containers_by_id = {
        c.id: c
        for c in session.execute(select(Container).where(Container.space_id == space_id)).scalars().all()
    }
    users_by_id = (
        {
            u.id: u
            for u in session.execute(select(User).where(User.space_id == space_id)).scalars().all()
        }
        if include_users
        else {}
    )
    return defs_by_id, items_by_id, containers_by_id, users_by_id


def _serialize_definition(
    session,
    space_id: uuid.UUID,
    task_def: TaskDefinition,
    defs_by_id: dict[uuid.UUID, TaskDefinition] | None = None,
    items_by_id: dict[uuid.UUID, Item] | None = None,
    containers_by_id: dict[uuid.UUID, Container] | None = None,
) -> dict[str, Any]:
    if defs_by_id is None or items_by_id is None or containers_by_id is None:
        loaded_defs, loaded_items, loaded_containers, _ = _load_space_lookup_maps(
            session, space_id, include_users=False
        )
        defs_by_id = defs_by_id if defs_by_id is not None else loaded_defs
        items_by_id = items_by_id if items_by_id is not None else loaded_items
        containers_by_id = containers_by_id if containers_by_id is not None else loaded_containers

    asset = items_by_id.get(task_def.asset_id) if task_def.asset_id else None
    container = containers_by_id.get(task_def.container_id) if task_def.container_id else None

    base_out = TaskDefinitionOut.model_validate(task_def).model_dump(mode="json")
    base_out["asset_name"] = asset.name if asset else None
    base_out["container_name"] = container.name if container else None
    base_out["resource_requirements"] = [
        _serialize_resource_req(req, items_by_id) for req in (task_def.resource_requirements or [])
    ]
    base_out["follow_up_rules"] = [
        _serialize_followup_rule(rule, defs_by_id)
        for rule in sorted(task_def.follow_up_rules or [], key=lambda r: (r.sort_order, str(r.id)))
    ]
    return base_out


def _serialize_instance(
    session,
    space_id: uuid.UUID,
    inst: TaskInstance,
    defs_by_id: dict[uuid.UUID, TaskDefinition] | None = None,
    items_by_id: dict[uuid.UUID, Item] | None = None,
    containers_by_id: dict[uuid.UUID, Container] | None = None,
    users_by_id: dict[uuid.UUID, User] | None = None,
    parent_titles_by_id: dict[uuid.UUID, str] | None = None,
) -> dict[str, Any]:
    if defs_by_id is None or items_by_id is None or containers_by_id is None or users_by_id is None:
        loaded_defs, loaded_items, loaded_containers, loaded_users = _load_space_lookup_maps(
            session, space_id, include_users=(users_by_id is None)
        )
        defs_by_id = defs_by_id if defs_by_id is not None else loaded_defs
        items_by_id = items_by_id if items_by_id is not None else loaded_items
        containers_by_id = containers_by_id if containers_by_id is not None else loaded_containers
        users_by_id = users_by_id if users_by_id is not None else loaded_users

    task_def = defs_by_id.get(inst.task_def_id) or inst.task_definition
    asset = items_by_id.get(task_def.asset_id) if task_def and task_def.asset_id else None
    container = containers_by_id.get(task_def.container_id) if task_def and task_def.container_id else None
    assignee = users_by_id.get(inst.assigned_to) if inst.assigned_to else None

    parent_title: str | None = None
    if inst.parent_instance_id:
        if parent_titles_by_id is not None:
            parent_title = parent_titles_by_id.get(inst.parent_instance_id)
        else:
            parent_inst = session.execute(
                select(TaskInstance).where(
                    TaskInstance.id == inst.parent_instance_id,
                    TaskInstance.space_id == space_id,
                )
            ).scalar_one_or_none()
            if parent_inst and parent_inst.task_def_id in defs_by_id:
                parent_title = defs_by_id[parent_inst.task_def_id].title

    now_utc = datetime.now(timezone.utc)
    due_utc = ensure_utc(inst.due_at)
    bonus_eligible = bool(
        inst.parent_instance_id is not None
        and due_utc is not None
        and inst.status not in ("DONE", "SKIPPED")
        and now_utc <= due_utc
    )

    out = TaskInstanceOut.model_validate(inst).model_dump(mode="json")
    out["assigned_to_email"] = assignee.email if assignee else None
    out["parent_task_title"] = parent_title
    out["is_chained_deadline_bonus_eligible"] = bonus_eligible

    if task_def:
        out["task_title"] = task_def.title
        out["task_summary"] = task_def.summary
        out["category"] = task_def.category
        out["estimated_minutes"] = task_def.estimated_minutes
        out["difficulty_weight"] = task_def.difficulty_weight
        out["base_points"] = task_def.base_points
        out["knowledge_status"] = task_def.knowledge_status
        out["knowledge_content"] = task_def.knowledge_content or {"steps": [], "pitfalls": [], "equipment_notes": []}
        out["asset_id"] = str(task_def.asset_id) if task_def.asset_id else None
        out["asset_name"] = asset.name if asset else None
        out["container_id"] = str(task_def.container_id) if task_def.container_id else None
        out["container_name"] = container.name if container else None
        out["resource_requirements"] = [
            _serialize_resource_req(req, items_by_id) for req in (task_def.resource_requirements or [])
        ]
        out["optional_follow_ups"] = [
            _serialize_followup_rule(rule, defs_by_id)
            for rule in sorted(task_def.follow_up_rules or [], key=lambda r: (r.sort_order, str(r.id)))
            if rule.is_optional
        ]

    return out


# ---------------------------------------------------------------------------
# Task Definitions Endpoints
# ---------------------------------------------------------------------------

@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/definitions", methods=["GET"])
@tasks_bp.route("/api/tasks/definitions", methods=["GET"])
def list_task_definitions(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    authorize_space_access(session, target_space_id, required_capability="space:read")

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

    task_def = session.execute(
        select(TaskDefinition).where(TaskDefinition.id == task_def_id, TaskDefinition.space_id == target_space_id)
    ).scalar_one_or_none()
    if not task_def:
        return jsonify({"error": "TaskDefinition not found in this space"}), 404

    data = request.get_json(silent=True) or {}
    due_at: datetime | None = None
    assigned_to: uuid.UUID | None = None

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

    try:
        inst = create_task_instance(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            task_def=task_def,
            assigned_to=assigned_to,
            use_default_assignment=(assigned_to is None),
            status="OPEN",
            due_at=due_at,
        )
        session.commit()
        return jsonify(_serialize_instance(session, target_space_id, inst)), 201
    except Exception:
        session.rollback()
        raise


# ---------------------------------------------------------------------------
# Task Instances Endpoints
# ---------------------------------------------------------------------------

@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances", methods=["GET"])
@tasks_bp.route("/api/tasks/instances", methods=["GET"])
def list_task_instances(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:read")

    # Automatically promote any SCHEDULED instances whose available_at <= now
    promoted = promote_due_scheduled_instances(session, target_space_id)
    if promoted:
        session.commit()

    view = request.args.get("view", "").strip().lower()
    assigned_to_param = request.args.get("assigned_to", "").strip()

    stmt = select(TaskInstance).where(TaskInstance.space_id == target_space_id)

    if view == "ready_now":
        stmt = stmt.where(TaskInstance.status.in_(["OPEN", "IN_PROGRESS", "SNOOZED"]))
    elif view == "scheduled_waiting":
        stmt = stmt.where(TaskInstance.status == "SCHEDULED")
    elif view == "bounty_pool":
        stmt = stmt.where(
            TaskInstance.status.in_(["OPEN", "IN_PROGRESS", "SNOOZED"]),
            TaskInstance.assigned_to.is_(None),
        )
    elif view in ("history", "completed"):
        stmt = stmt.where(TaskInstance.status.in_(["DONE", "SKIPPED"]))

    if assigned_to_param:
        if assigned_to_param.lower() == "me":
            stmt = stmt.where(TaskInstance.assigned_to == user.id)
        else:
            try:
                assignee_uuid = uuid.UUID(assigned_to_param)
            except ValueError:
                return jsonify({"error": "Invalid assigned_to UUID"}), 400
            stmt = stmt.where(TaskInstance.assigned_to == assignee_uuid)

    stmt = stmt.order_by(TaskInstance.available_at.asc(), TaskInstance.created_at.desc())
    instances = session.execute(stmt).scalars().all()

    defs_map, items_map, containers_map, users_map = _load_space_lookup_maps(
        session, target_space_id, include_users=True
    )

    all_instances_in_space = session.execute(
        select(TaskInstance.id, TaskInstance.task_def_id).where(TaskInstance.space_id == target_space_id)
    ).all()
    parent_titles_map = {
        row_id: defs_map[row_def_id].title
        for row_id, row_def_id in all_instances_in_space
        if row_def_id in defs_map
    }

    return jsonify(
        [
            _serialize_instance(
                session,
                target_space_id,
                inst,
                defs_map,
                items_map,
                containers_map,
                users_map,
                parent_titles_map,
            )
            for inst in instances
        ]
    ), 200


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/complete", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/complete", methods=["POST"])
def complete_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceCompleteInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    # Merge flat KCS inline fields with nested kcs_updates
    merged_kcs = KCSCompletionUpdates(
        update_estimate=bool(payload.update_estimate or (payload.kcs_updates.update_estimate if payload.kcs_updates else False)),
        append_step=payload.append_step if payload.append_step is not None else (payload.kcs_updates.append_step if payload.kcs_updates else None),
        append_pitfall=payload.append_pitfall if payload.append_pitfall is not None else (payload.kcs_updates.append_pitfall if payload.kcs_updates else None),
        append_equipment_note=(
            payload.append_equipment_note
            if payload.append_equipment_note is not None
            else (payload.kcs_updates.append_equipment_note if payload.kcs_updates else None)
        ),
        mark_verified=bool(payload.mark_verified or (payload.kcs_updates.mark_verified if payload.kcs_updates else False)),
    )

    try:
        result = complete_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            member_id=payload.member_id or user.id,
            actual_minutes=payload.actual_minutes,
            kcs_updates=merged_kcs,
            triggered_optional_rules=payload.triggered_optional_rules,
            completion_notes=payload.completion_notes,
        )
        session.commit()

        defs_map, items_map, containers_map, users_map = _load_space_lookup_maps(
            session, target_space_id, include_users=True
        )
        return jsonify(
            {
                "instance": _serialize_instance(
                    session,
                    target_space_id,
                    result["instance"],
                    defs_map,
                    items_map,
                    containers_map,
                    users_map,
                ),
                "points_earned": result["points_earned"],
                "bonus_applied": result["bonus_applied"],
                "next_recurrence_instance": (
                    _serialize_instance(
                        session,
                        target_space_id,
                        result["next_recurrence_instance"],
                        defs_map,
                        items_map,
                        containers_map,
                        users_map,
                    )
                    if result["next_recurrence_instance"]
                    else None
                ),
                "spawned_follow_ups": [
                    _serialize_instance(
                        session,
                        target_space_id,
                        child,
                        defs_map,
                        items_map,
                        containers_map,
                        users_map,
                    )
                    for child in result["spawned_follow_ups"]
                ],
                "deducted_resources": result["deducted_resources"],
            }
        ), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/snooze", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/snooze", methods=["POST"])
def snooze_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceSnoozeInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        inst = snooze_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            actor_id=user.id,
            new_due_at=payload.due_at,
            snooze_minutes=payload.snooze_minutes,
        )
        session.commit()
        return jsonify(_serialize_instance(session, target_space_id, inst)), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/skip", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/skip", methods=["POST"])
def skip_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceSkipInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        result = skip_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            actor_id=user.id,
            reason=payload.reason,
        )
        session.commit()
        defs_map, items_map, containers_map, users_map = _load_space_lookup_maps(
            session, target_space_id, include_users=True
        )
        return jsonify(
            {
                "instance": _serialize_instance(
                    session,
                    target_space_id,
                    result["instance"],
                    defs_map,
                    items_map,
                    containers_map,
                    users_map,
                ),
                "points_earned": 0,
                "next_recurrence_instance": (
                    _serialize_instance(
                        session,
                        target_space_id,
                        result["next_recurrence_instance"],
                        defs_map,
                        items_map,
                        containers_map,
                        users_map,
                    )
                    if result["next_recurrence_instance"]
                    else None
                ),
            }
        ), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/claim", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/claim", methods=["POST"])
def claim_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceClaimInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        inst = claim_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            member_id=payload.member_id or user.id,
            actor_id=user.id,
        )
        session.commit()
        return jsonify(_serialize_instance(session, target_space_id, inst)), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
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


# ---------------------------------------------------------------------------
# Rewards Endpoints
# ---------------------------------------------------------------------------

@tasks_bp.route("/api/spaces/<uuid:space_id>/rewards/summary", methods=["GET"])
@tasks_bp.route("/api/rewards/summary", methods=["GET"])
def rewards_summary_endpoint(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    authorize_space_access(session, target_space_id, required_capability="space:read")

    members = session.execute(
        select(User).where(User.space_id == target_space_id).order_by(User.email)
    ).scalars().all()
    users_map = {m.id: m for m in members}

    balances_rows = session.execute(
        select(RewardLedger.member_id, func.coalesce(func.sum(RewardLedger.points_delta), 0))
        .where(RewardLedger.space_id == target_space_id)
        .group_by(RewardLedger.member_id)
    ).all()
    balance_map = {member_id: int(total or 0) for member_id, total in balances_rows}

    member_summaries = [
        MemberRewardBalanceOut(
            member_id=m.id,
            email=m.email,
            subject_id=m.subject_id,
            role_name=m.role.name if m.role else None,
            balance=balance_map.get(m.id, 0),
        )
        for m in members
    ]

    recent_entries = session.execute(
        select(RewardLedger)
        .where(RewardLedger.space_id == target_space_id)
        .order_by(RewardLedger.created_at.desc())
        .limit(50)
    ).scalars().all()

    recent_out = [
        RewardLedgerOut(
            id=entry.id,
            space_id=entry.space_id,
            member_id=entry.member_id,
            member_email=users_map[entry.member_id].email if entry.member_id in users_map else None,
            instance_id=entry.instance_id,
            points_delta=entry.points_delta,
            reason=entry.reason,
            created_at=entry.created_at,
        )
        for entry in recent_entries
    ]

    summary = RewardSummaryOut(
        space_id=target_space_id,
        members=member_summaries,
        recent_ledger=recent_out,
    )
    return jsonify(summary.model_dump(mode="json")), 200


@tasks_bp.route("/api/spaces/<uuid:space_id>/rewards/redeem", methods=["POST"])
@tasks_bp.route("/api/rewards/redeem", methods=["POST"])
def rewards_redeem_endpoint(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = RewardRedeemInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    target_member_id = payload.member_id or user.id

    try:
        entry = redeem_rewards(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            member_id=target_member_id,
            points=payload.points,
            reason=payload.reason,
        )
        session.commit()
        new_balance = get_member_reward_balance(session, target_space_id, target_member_id)
        member = session.execute(select(User).where(User.id == target_member_id)).scalar_one_or_none()
        ledger_out = RewardLedgerOut(
            id=entry.id,
            space_id=entry.space_id,
            member_id=entry.member_id,
            member_email=member.email if member else None,
            instance_id=entry.instance_id,
            points_delta=entry.points_delta,
            reason=entry.reason,
            created_at=entry.created_at,
        )
        return jsonify(
            {
                "ledger_entry": ledger_out.model_dump(mode="json"),
                "new_balance": new_balance,
            }
        ), 201
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
