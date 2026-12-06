from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.tasks import RecurrenceRule, TaskDefinition, TaskInstance, TaskResourceRequirement
from app.schemas.tasks import TaskDefinitionCreate, TaskDefinitionUpdate
from app.services.event_service import emit_event
from app.services.tasks.common import (
    TaskNotFoundError,
    _task_def_event_context,
    _validate_recurrence_payload,
    _validate_space_foreign_keys,
    calculate_base_points,
    ensure_utc,
    validate_active_profile,
)
from app.services.tasks.executions import create_task_instance
from app.services.tasks.knowledge import _normalize_knowledge_content


def create_task_definition(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: TaskDefinitionCreate | dict[str, Any],
    create_immediate_instance: bool | None = None,
    now: datetime | None = None,
) -> tuple[TaskDefinition, TaskInstance | None]:
    """Creates a TaskDefinition (with optional RecurrenceRule, ResourceRequirements, and immediate TaskInstance)."""
    data = payload if isinstance(payload, TaskDefinitionCreate) else TaskDefinitionCreate.model_validate(payload)
    spawn_immediate = data.create_immediate_instance if create_immediate_instance is None else create_immediate_instance

    resource_ids = [r.resource_id for r in data.resource_requirements if r.resource_id is not None]
    template_ids = [r.template_id for r in data.resource_requirements if r.template_id is not None]
    _validate_space_foreign_keys(
        session=session,
        space_id=space_id,
        asset_id=data.asset_id,
        container_id=data.container_id,
        assignee_id=data.default_assignee_id,
        resource_ids=resource_ids,
        template_ids=template_ids,
    )

    if data.recurrence_rule is not None:
        _validate_recurrence_payload(
            data.recurrence_rule.mode,
            data.recurrence_rule.rrule_string,
            data.recurrence_rule.interval_days,
        )

    base_pts = (
        data.base_points
        if data.base_points is not None
        else calculate_base_points(data.estimated_minutes, data.difficulty_weight)
    )

    resolved_default_assignee_id = data.default_assignee_id
    resolved_default_profile_id = data.default_assignee_profile_id
    if resolved_default_profile_id is not None:
        prof = validate_active_profile(session, space_id, resolved_default_profile_id)
        resolved_default_assignee_id = prof.membership_id
    elif resolved_default_assignee_id is not None:
        from app.services.identity_service import get_linked_profile_id_for_membership
        resolved_default_profile_id = get_linked_profile_id_for_membership(
            session, space_id, resolved_default_assignee_id
        )

    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=space_id,
        title=data.title,
        summary=data.summary,
        asset_id=data.asset_id,
        container_id=data.container_id,
        category=data.category.strip() if data.category else None,
        estimated_minutes=data.estimated_minutes,
        difficulty_weight=data.difficulty_weight,
        base_points=base_pts,
        knowledge_status=data.knowledge_status,
        knowledge_content=_normalize_knowledge_content(data.knowledge_content),
        default_assignment_mode=data.default_assignment_mode,
        default_assignee_id=resolved_default_assignee_id,
        default_assignee_profile_id=resolved_default_profile_id,
    )
    session.add(task_def)
    session.flush()

    if data.recurrence_rule is not None:
        rule = RecurrenceRule(
            id=uuid.uuid4(),
            space_id=space_id,
            task_def_id=task_def.id,
            mode=data.recurrence_rule.mode,
            rrule_string=data.recurrence_rule.rrule_string.strip() if data.recurrence_rule.rrule_string else None,
            interval_days=data.recurrence_rule.interval_days,
            trigger_condition=data.recurrence_rule.trigger_condition,
            grace_period_days=data.recurrence_rule.grace_period_days,
            is_active=data.recurrence_rule.is_active,
        )
        session.add(rule)

    for req in data.resource_requirements:
        session.add(
            TaskResourceRequirement(
                id=uuid.uuid4(),
                space_id=space_id,
                task_def_id=task_def.id,
                resource_id=req.resource_id,
                template_id=req.template_id,
                ingredient_key=req.ingredient_key,
                unit=req.unit,
                quantity_needed=Decimal(str(req.quantity_needed)).quantize(Decimal("0.01")),
                is_consumable=req.is_consumable,
            )
        )

    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_DEFINITION_CREATED",
        payload={
            "task_def_id": str(task_def.id),
            **_task_def_event_context(task_def),
            "category": task_def.category,
            "knowledge_status": task_def.knowledge_status,
            "base_points": task_def.base_points,
        },
    )

    immediate_instance: TaskInstance | None = None
    if spawn_immediate:
        now_utc = ensure_utc(now) or datetime.now(timezone.utc)
        immediate_instance = create_task_instance(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            task_def=task_def,
            due_at=ensure_utc(data.initial_due_at),
            available_at=now_utc,
        )

    return task_def, immediate_instance


def create_quick_task(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    title: str,
    create_immediate_instance: bool = True,
    now: datetime | None = None,
) -> tuple[TaskDefinition, TaskInstance | None]:
    """Quick Capture helper: creates a DRAFT TaskDefinition with title only (+ optional immediate OPEN instance)."""
    payload = TaskDefinitionCreate(
        title=title,
        create_immediate_instance=create_immediate_instance,
    )
    return create_task_definition(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        payload=payload,
        create_immediate_instance=create_immediate_instance,
        now=now,
    )


def update_task_definition(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    task_def_id: uuid.UUID,
    payload: TaskDefinitionUpdate | dict[str, Any],
) -> TaskDefinition:
    task_def = session.execute(
        select(TaskDefinition)
        .options(
            selectinload(TaskDefinition.recurrence_rule),
            selectinload(TaskDefinition.resource_requirements),
        )
        .where(TaskDefinition.id == task_def_id, TaskDefinition.space_id == space_id)
    ).scalar_one_or_none()
    if not task_def:
        raise TaskNotFoundError(f"TaskDefinition '{task_def_id}' not found in space '{space_id}'")

    data = payload if isinstance(payload, TaskDefinitionUpdate) else TaskDefinitionUpdate.model_validate(payload)
    updates = data.model_dump(exclude_unset=True)

    _validate_space_foreign_keys(
        session=session,
        space_id=space_id,
        asset_id=updates.get("asset_id"),
        container_id=updates.get("container_id"),
        assignee_id=updates.get("default_assignee_id"),
        resource_ids=[r.resource_id for r in data.resource_requirements if r.resource_id is not None]
        if data.resource_requirements is not None
        else None,
        template_ids=[r.template_id for r in data.resource_requirements if r.template_id is not None]
        if data.resource_requirements is not None
        else None,
    )

    if "default_assignee_profile_id" in updates:
        pid = updates["default_assignee_profile_id"]
        if pid is not None:
            prof = validate_active_profile(session, space_id, pid)
            task_def.default_assignee_profile_id = prof.id
            task_def.default_assignee_id = prof.membership_id
        else:
            task_def.default_assignee_profile_id = None
            if "default_assignee_id" not in updates:
                task_def.default_assignee_id = None
    elif "default_assignee_id" in updates:
        uid = updates["default_assignee_id"]
        if uid is not None:
            from app.services.identity_service import get_linked_profile_id_for_membership
            task_def.default_assignee_profile_id = get_linked_profile_id_for_membership(session, space_id, uid)
        else:
            task_def.default_assignee_profile_id = None

    for simple_field in (
        "title",
        "summary",
        "asset_id",
        "container_id",
        "category",
        "estimated_minutes",
        "difficulty_weight",
        "base_points",
        "knowledge_status",
        "default_assignment_mode",
        "is_archived",
    ):
        if simple_field in updates:
            val = updates[simple_field]
            if simple_field == "category" and isinstance(val, str):
                val = val.strip() or None
            setattr(task_def, simple_field, val)
    if "default_assignee_id" in updates and "default_assignee_profile_id" not in updates:
        task_def.default_assignee_id = updates["default_assignee_id"]

    # Recompute base_points if timing/difficulty changed and base_points wasn't explicitly specified in patch
    if "base_points" not in updates and ("estimated_minutes" in updates or "difficulty_weight" in updates):
        task_def.base_points = calculate_base_points(task_def.estimated_minutes, task_def.difficulty_weight)

    if data.knowledge_content is not None:
        task_def.knowledge_content = _normalize_knowledge_content(data.knowledge_content)

    if "recurrence_rule" in updates:
        if data.recurrence_rule is None:
            if task_def.recurrence_rule is not None:
                session.delete(task_def.recurrence_rule)
        else:
            _validate_recurrence_payload(
                data.recurrence_rule.mode,
                data.recurrence_rule.rrule_string,
                data.recurrence_rule.interval_days,
            )
            if task_def.recurrence_rule is None:
                session.add(
                    RecurrenceRule(
                        id=uuid.uuid4(),
                        space_id=space_id,
                        task_def_id=task_def.id,
                        mode=data.recurrence_rule.mode,
                        rrule_string=data.recurrence_rule.rrule_string,
                        interval_days=data.recurrence_rule.interval_days,
                        trigger_condition=data.recurrence_rule.trigger_condition,
                        grace_period_days=data.recurrence_rule.grace_period_days,
                        is_active=data.recurrence_rule.is_active,
                    )
                )
            else:
                rr = task_def.recurrence_rule
                rr.mode = data.recurrence_rule.mode
                rr.rrule_string = data.recurrence_rule.rrule_string
                rr.interval_days = data.recurrence_rule.interval_days
                rr.trigger_condition = data.recurrence_rule.trigger_condition
                rr.grace_period_days = data.recurrence_rule.grace_period_days
                rr.is_active = data.recurrence_rule.is_active

    if data.resource_requirements is not None:
        for existing_req in list(task_def.resource_requirements):
            session.delete(existing_req)
        session.flush()
        for req in data.resource_requirements:
            session.add(
                TaskResourceRequirement(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    task_def_id=task_def.id,
                    resource_id=req.resource_id,
                    template_id=req.template_id,
                    ingredient_key=req.ingredient_key,
                    unit=req.unit,
                    quantity_needed=Decimal(str(req.quantity_needed)).quantize(Decimal("0.01")),
                    is_consumable=req.is_consumable,
                )
            )

    session.flush()
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_DEFINITION_UPDATED",
        payload={
            "task_def_id": str(task_def.id),
            **_task_def_event_context(task_def),
            "updated_fields": sorted(updates.keys()),
            "knowledge_status": task_def.knowledge_status,
        },
    )
    return task_def
