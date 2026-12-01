from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from dateutil.rrule import rrulestr
from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Container,
    Item,
    ItemTemplate,
    RecurrenceRule,
    RewardLedger,
    TaskDefinition,
    TaskFollowUpRule,
    TaskInstance,
    TaskResourceRequirement,
    User,
)
from app.schemas import (
    FoodConsumeRequest,
    KCSCompletionUpdates,
    KnowledgeContentSchema,
    TaskDefinitionCreate,
    TaskDefinitionUpdate,
)
from app.services.event_service import emit_event
from app.services.unit_service import convert_quantity, normalize_unit_key


class TaskValidationError(ValueError):
    """Raised when task domain validation fails (400/422)."""


class TaskCycleValidationError(TaskValidationError):
    """Raised when a TaskFollowUpRule introduces a circular dependency (400)."""


class TaskNotFoundError(LookupError):
    """Raised when a task entity is not found in the active space (404)."""


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalizes naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def calculate_base_points(estimated_minutes: int, difficulty_weight: int) -> int:
    """
    Spec Section 4.4:
    base_points = round(estimated_minutes * (1 + (difficulty_weight - 1) * 0.25))
    """
    return int(round(estimated_minutes * (1 + (difficulty_weight - 1) * 0.25)))


def _normalize_knowledge_content(raw: dict[str, Any] | KnowledgeContentSchema | None) -> dict[str, list[str]]:
    if isinstance(raw, KnowledgeContentSchema):
        return {
            "steps": list(raw.steps),
            "pitfalls": list(raw.pitfalls),
            "equipment_notes": list(raw.equipment_notes),
        }
    data = raw or {}
    return {
        "steps": [str(s).strip() for s in (data.get("steps") or []) if str(s).strip()],
        "pitfalls": [str(p).strip() for p in (data.get("pitfalls") or []) if str(p).strip()],
        "equipment_notes": [str(n).strip() for n in (data.get("equipment_notes") or []) if str(n).strip()],
    }


def _task_def_event_context(task_def: TaskDefinition | None) -> dict[str, Any]:
    """Return common task definition metadata included in task event payloads."""
    if not task_def:
        return {"title": None, "container_id": None, "asset_id": None}
    return {
        "title": task_def.title,
        "container_id": str(task_def.container_id) if task_def.container_id else None,
        "asset_id": str(task_def.asset_id) if task_def.asset_id else None,
    }


def _validate_space_foreign_keys(
    session: Session,
    space_id: uuid.UUID,
    asset_id: uuid.UUID | None = None,
    container_id: uuid.UUID | None = None,
    assignee_id: uuid.UUID | None = None,
    resource_ids: list[uuid.UUID] | None = None,
    template_ids: list[uuid.UUID] | None = None,
) -> None:
    if asset_id is not None:
        asset = session.execute(
            select(Item.id).where(Item.id == asset_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if not asset:
            raise TaskValidationError(f"Asset item '{asset_id}' not found in space '{space_id}'")

    if container_id is not None:
        container = session.execute(
            select(Container.id).where(Container.id == container_id, Container.space_id == space_id)
        ).scalar_one_or_none()
        if not container:
            raise TaskValidationError(f"Container '{container_id}' not found in space '{space_id}'")

    if assignee_id is not None:
        member = session.execute(
            select(User.id).where(User.id == assignee_id, User.space_id == space_id)
        ).scalar_one_or_none()
        if not member:
            raise TaskValidationError(f"User '{assignee_id}' not found in space '{space_id}'")

    if resource_ids:
        existing_ids = set(
            session.execute(
                select(Item.id).where(Item.space_id == space_id, Item.id.in_(resource_ids))
            ).scalars().all()
        )
        missing = [str(rid) for rid in resource_ids if rid not in existing_ids]
        if missing:
            raise TaskValidationError(f"Resource item(s) not found in space '{space_id}': {', '.join(missing)}")

    if template_ids:
        existing_tids = set(
            session.execute(
                select(ItemTemplate.id).where(
                    ItemTemplate.space_id == space_id, ItemTemplate.id.in_(template_ids)
                )
            ).scalars().all()
        )
        missing_tids = [str(tid) for tid in template_ids if tid not in existing_tids]
        if missing_tids:
            raise TaskValidationError(
                f"Template(s) not found in space '{space_id}': {', '.join(missing_tids)}"
            )


def _validate_recurrence_payload(mode: str, rrule_string: str | None, interval_days: int | None) -> None:
    if mode == "FIXED":
        if not rrule_string or not rrule_string.strip():
            raise TaskValidationError("rrule_string is required when recurrence mode is FIXED")
        try:
            rrulestr(rrule_string.strip(), dtstart=datetime(2026, 1, 1, tzinfo=timezone.utc))
        except Exception as exc:
            raise TaskValidationError(f"Invalid RFC 5545 rrule_string '{rrule_string}': {exc}") from exc
    elif mode == "FLOATING":
        if interval_days is None or interval_days < 1:
            raise TaskValidationError("interval_days (>= 1) is required when recurrence mode is FLOATING")


def resolve_assignee_for_definition(
    session: Session,
    space_id: uuid.UUID,
    task_def: TaskDefinition,
) -> uuid.UUID | None:
    """
    Resolves the member UUID for a new instance based on TaskDefinition.default_assignment_mode:
    - BOUNTY_POOL -> None (unassigned)
    - DIRECT -> task_def.default_assignee_id
    - ROUND_ROBIN -> rotates deterministically across Users in space_id ordered by User.id
    """
    mode = (task_def.default_assignment_mode or "BOUNTY_POOL").upper()
    if mode == "BOUNTY_POOL":
        return None
    if mode == "DIRECT":
        return task_def.default_assignee_id

    if mode == "ROUND_ROBIN":
        member_ids = list(
            session.execute(
                select(User.id).where(User.space_id == space_id).order_by(User.id)
            ).scalars().all()
        )
        if not member_ids:
            return None

        last_id = task_def.last_assigned_member_id
        if last_id in member_ids:
            next_idx = (member_ids.index(last_id) + 1) % len(member_ids)
        else:
            next_idx = 0

        chosen = member_ids[next_idx]
        task_def.last_assigned_member_id = chosen
        return chosen

    return None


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
        default_assignee_id=data.default_assignee_id,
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
        "default_assignee_id",
        "is_archived",
    ):
        if simple_field in updates:
            val = updates[simple_field]
            if simple_field == "category" and isinstance(val, str):
                val = val.strip() or None
            setattr(task_def, simple_field, val)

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


def create_task_instance(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    task_def: TaskDefinition,
    assigned_to: uuid.UUID | None = None,
    use_default_assignment: bool = True,
    status: str = "OPEN",
    available_at: datetime | None = None,
    due_at: datetime | None = None,
    parent_instance_id: uuid.UUID | None = None,
    chain_root_id: uuid.UUID | None = None,
) -> TaskInstance:
    now_utc = datetime.now(timezone.utc)
    avail = ensure_utc(available_at) or now_utc
    resolved_assignee = (
        assigned_to
        if (assigned_to is not None or not use_default_assignment)
        else resolve_assignee_for_definition(session, space_id, task_def)
    )
    instance = TaskInstance(
        id=uuid.uuid4(),
        space_id=space_id,
        task_def_id=task_def.id,
        assigned_to=resolved_assignee,
        status=status,
        parent_instance_id=parent_instance_id,
        chain_root_id=chain_root_id,
        available_at=avail,
        due_at=ensure_utc(due_at),
    )
    session.add(instance)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_INSTANCE_CREATED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(task_def.id),
            **_task_def_event_context(task_def),
            "status": instance.status,
            "assigned_to": str(instance.assigned_to) if instance.assigned_to else None,
            "parent_instance_id": str(parent_instance_id) if parent_instance_id else None,
            "chain_root_id": str(chain_root_id) if chain_root_id else None,
        },
    )
    return instance


def validate_followup_dag(
    session: Session,
    space_id: uuid.UUID,
    source_task_def_id: uuid.UUID,
    target_task_def_id: uuid.UUID,
) -> None:
    """
    Runs a Depth-First Search (DFS) across TaskFollowUpRule edges in space_id.
    Raises TaskCycleValidationError if adding edge (source -> target) introduces a cycle.
    """
    if source_task_def_id == target_task_def_id:
        raise TaskCycleValidationError("Self-referencing follow-up rule is forbidden (A -> A).")

    rules = session.execute(
        select(TaskFollowUpRule.source_task_def_id, TaskFollowUpRule.target_task_def_id).where(
            TaskFollowUpRule.space_id == space_id
        )
    ).all()

    adjacency: dict[uuid.UUID, list[uuid.UUID]] = {}
    for src, tgt in rules:
        adjacency.setdefault(src, []).append(tgt)

    # DFS from target_task_def_id: if source_task_def_id is reachable, edge (source -> target) closes a cycle
    stack: list[uuid.UUID] = [target_task_def_id]
    visited: set[uuid.UUID] = set()

    while stack:
        current = stack.pop()
        if current == source_task_def_id:
            raise TaskCycleValidationError(
                f"Circular dependency detected in task follow-up chain involving '{source_task_def_id}' and '{target_task_def_id}'."
            )
        if current in visited:
            continue
        visited.add(current)
        for nxt in adjacency.get(current, []):
            if nxt not in visited:
                stack.append(nxt)


def add_follow_up_rule(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    source_task_def_id: uuid.UUID,
    target_task_def_id: uuid.UUID,
    trigger_status: str = "DONE",
    delay_minutes: int = 0,
    due_window_minutes: int | None = None,
    assignment_mode: str = "USE_TARGET_DEFAULT",
    is_optional: bool = False,
    sort_order: int = 0,
) -> TaskFollowUpRule:
    source_def = session.execute(
        select(TaskDefinition).where(TaskDefinition.id == source_task_def_id, TaskDefinition.space_id == space_id)
    ).scalar_one_or_none()
    if not source_def:
        raise TaskNotFoundError(f"Source TaskDefinition '{source_task_def_id}' not found in space '{space_id}'")

    target_def = session.execute(
        select(TaskDefinition).where(TaskDefinition.id == target_task_def_id, TaskDefinition.space_id == space_id)
    ).scalar_one_or_none()
    if not target_def:
        raise TaskNotFoundError(f"Target TaskDefinition '{target_task_def_id}' not found in space '{space_id}'")

    validate_followup_dag(session, space_id, source_task_def_id, target_task_def_id)

    rule = TaskFollowUpRule(
        id=uuid.uuid4(),
        space_id=space_id,
        source_task_def_id=source_task_def_id,
        target_task_def_id=target_task_def_id,
        trigger_status=trigger_status.strip().upper(),
        delay_minutes=delay_minutes,
        due_window_minutes=due_window_minutes,
        assignment_mode=assignment_mode.strip().upper(),
        is_optional=is_optional,
        sort_order=sort_order,
    )
    session.add(rule)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_FOLLOWUP_RULE_CREATED",
        payload={
            "rule_id": str(rule.id),
            "source_task_def_id": str(source_task_def_id),
            "target_task_def_id": str(target_task_def_id),
            "source_title": source_def.title,
            "target_title": target_def.title,
            "delay_minutes": delay_minutes,
            "due_window_minutes": due_window_minutes,
            "assignment_mode": rule.assignment_mode,
            "is_optional": is_optional,
        },
    )
    return rule


def promote_due_scheduled_instances(
    session: Session,
    space_id: uuid.UUID,
    now: datetime | None = None,
    actor_id: uuid.UUID | None = None,
) -> list[TaskInstance]:
    """
    Promotes any SCHEDULED task instances in space_id whose available_at <= now to OPEN.
    """
    now_utc = ensure_utc(now) or datetime.now(timezone.utc)
    scheduled = session.execute(
        select(TaskInstance).where(
            TaskInstance.space_id == space_id,
            TaskInstance.status == "SCHEDULED",
        )
    ).scalars().all()

    promoted: list[TaskInstance] = []
    for inst in scheduled:
        avail = ensure_utc(inst.available_at)
        if avail is not None and avail <= now_utc:
            inst.status = "OPEN"
            promoted.append(inst)
            if actor_id is not None:
                emit_event(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    event_type="TASK_INSTANCE_PROMOTED",
                    payload={
                        "instance_id": str(inst.id),
                        "task_def_id": str(inst.task_def_id),
                        "available_at": avail.isoformat(),
                    },
                )
    if promoted:
        session.flush()
    return promoted


def compute_next_recurrence_due_at(
    rule: RecurrenceRule | None,
    completed_at: datetime,
    previous_due_at: datetime | None,
) -> datetime | None:
    if rule is None or not rule.is_active:
        return None
    mode = (rule.mode or "").upper()
    comp_utc = ensure_utc(completed_at) or datetime.now(timezone.utc)

    if mode == "TRIGGER":
        return None
    if mode == "FLOATING":
        if not rule.interval_days or rule.interval_days < 1:
            return None
        return comp_utc + timedelta(days=rule.interval_days)
    if mode == "FIXED":
        if not rule.rrule_string:
            return None
        anchor = ensure_utc(previous_due_at) or comp_utc
        # Build rrule anchored at scheduled due date (or completed_at if first run)
        rrule_obj = rrulestr(rule.rrule_string, dtstart=anchor.replace(tzinfo=None))
        next_naive = rrule_obj.after(anchor.replace(tzinfo=None), inc=False)
        if next_naive is None:
            return None
        return next_naive.replace(tzinfo=timezone.utc)
    return None


def _spawn_next_recurrence_if_needed(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    task_def: TaskDefinition,
    completed_at: datetime,
    previous_due_at: datetime | None,
) -> TaskInstance | None:
    next_due = compute_next_recurrence_due_at(task_def.recurrence_rule, completed_at, previous_due_at)
    if next_due is None:
        return None
    return create_task_instance(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        task_def=task_def,
        use_default_assignment=True,
        status="OPEN",
        available_at=completed_at,
        due_at=next_due,
    )


def _apply_kcs_updates(
    task_def: TaskDefinition,
    actual_minutes: int | None,
    kcs_updates: KCSCompletionUpdates | dict[str, Any] | None,
) -> dict[str, Any]:
    if not kcs_updates:
        return {}

    upd = (
        kcs_updates
        if isinstance(kcs_updates, KCSCompletionUpdates)
        else KCSCompletionUpdates.model_validate(kcs_updates)
    )
    applied: dict[str, Any] = {}

    if upd.update_estimate and actual_minutes is not None and actual_minutes >= 1:
        task_def.estimated_minutes = actual_minutes
        applied["estimated_minutes"] = actual_minutes

    content = _normalize_knowledge_content(task_def.knowledge_content)
    content_changed = False

    def _append_items(bucket: str, raw_val: str | list[str] | None) -> None:
        nonlocal content_changed
        if not raw_val:
            return
        values = [raw_val] if isinstance(raw_val, str) else list(raw_val)
        added: list[str] = []
        for item in values:
            cleaned = str(item).strip()
            if cleaned and cleaned not in content[bucket]:
                content[bucket].append(cleaned)
                added.append(cleaned)
                content_changed = True
        if added:
            applied[f"appended_{bucket}"] = added

    _append_items("steps", upd.append_step)
    _append_items("pitfalls", upd.append_pitfall)
    _append_items("equipment_notes", upd.append_equipment_note)

    if content_changed:
        # Reassign full dict so SQLAlchemy tracks JSONB modification
        task_def.knowledge_content = content

    if upd.mark_verified:
        task_def.knowledge_status = "VERIFIED"
        applied["knowledge_status"] = "VERIFIED"

    return applied


def _deduct_consumable_resources(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    instance: TaskInstance,
    task_def: TaskDefinition,
) -> list[dict[str, Any]]:
    from app.services.food_service import (
        FoodValidationError,
        compute_aggregate_ingredient_stock,
        consume_food,
    )
    from app.services.procurement_service import maybe_create_restock_suggestion

    deductions: list[dict[str, Any]] = []
    for req in task_def.resource_requirements:
        if not req.is_consumable:
            continue

        needed = Decimal(str(req.quantity_needed if req.quantity_needed is not None else 0)).quantize(
            Decimal("0.01")
        )

        # Generic template_id / ingredient_key FEFO deduction (EPIC 4)
        if req.resource_id is None and (req.template_id is not None or req.ingredient_key):
            if needed <= Decimal("0.00"):
                continue
            _agg, _mixed, matched = compute_aggregate_ingredient_stock(
                session=session,
                space_id=space_id,
                target_unit=req.unit or "pcs",
                template_id=req.template_id,
                ingredient_key=req.ingredient_key,
            )
            if not matched:
                continue
            try:
                res = consume_food(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    payload=FoodConsumeRequest(
                        template_id=req.template_id,
                        ingredient_key=req.ingredient_key,
                        quantity=needed,
                        unit=req.unit,
                    ),
                    trigger_restock=True,
                    task_instance_id=instance.id,
                    task_def_id=task_def.id,
                )
                for ch in res.lots_updated:
                    deductions.append(
                        {
                            "item_id": str(ch.item_id),
                            "item_name": ch.item_name,
                            "deducted": str(ch.deducted_quantity),
                            "new_quantity": str(ch.remaining_quantity),
                            "status": ch.status,
                        }
                    )
            except FoodValidationError:
                continue
            continue

        if req.resource_id is None:
            continue

        item = session.execute(
            select(Item).where(Item.id == req.resource_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if not item:
            continue

        deduct_in_item_unit = needed
        if req.unit and normalize_unit_key(req.unit) != normalize_unit_key(item.unit):
            converted = convert_quantity(needed, req.unit, item.unit)
            if converted is not None:
                deduct_in_item_unit = converted

        old_qty = Decimal(str(item.quantity if item.quantity is not None else 0))
        new_qty = max(Decimal("0.00"), (old_qty - deduct_in_item_unit).quantize(Decimal("0.01")))
        old_status = item.status
        item.quantity = new_qty
        if new_qty == Decimal("0.00") and item.status in ("AVAILABLE", "IN_USE"):
            item.status = "CONSUMED"
        session.flush()

        updates_payload: dict[str, Any] = {"quantity": str(new_qty)}
        if item.status != old_status:
            updates_payload["status"] = item.status

        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="ITEM_UPDATED",
            payload={
                "item_id": str(item.id),
                "updates": updates_payload,
                "reason": "task_consumable_deduction",
                "task_instance_id": str(instance.id),
                "task_def_id": str(task_def.id),
            },
        )
        maybe_create_restock_suggestion(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            item=item,
            source="TASK_RESTOCK",
            source_task_instance_id=instance.id,
        )
        deductions.append(
            {
                "item_id": str(item.id),
                "item_name": item.name,
                "deducted": str(deduct_in_item_unit),
                "new_quantity": str(new_qty),
                "status": item.status,
            }
        )
    return deductions


def complete_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    member_id: uuid.UUID,
    actual_minutes: int | None = None,
    kcs_updates: KCSCompletionUpdates | dict[str, Any] | None = None,
    triggered_optional_rules: list[uuid.UUID] | None = None,
    completion_notes: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Atomically completes a TaskInstance:
    - Marks status DONE, sets completed_at, actual_minutes, completion_notes
    - Applies inline KCS updates to TaskDefinition
    - Deducts consumable TaskResourceRequirement quantities from Item inventory & emits ITEM_UPDATED
    - Awards base_points (+20% bonus for chained follow-up completed within due_at) in RewardLedger
    - Generates next RecurrenceRule instance if active
    - Spawns TaskFollowUpRule chained instances (mandatory + selected optional)
    - Emits TASK_INSTANCE_COMPLETED event
    """
    instance = session.execute(
        select(TaskInstance)
        .options(
            selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.recurrence_rule),
            selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.resource_requirements),
            selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.follow_up_rules),
        )
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"TaskInstance '{instance_id}' is already closed with status '{instance.status}'")

    _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=member_id)

    completed_at = ensure_utc(now) or datetime.now(timezone.utc)
    if actual_minutes is not None and actual_minutes < 1:
        raise TaskValidationError("actual_minutes must be >= 1")

    instance.status = "DONE"
    instance.completed_at = completed_at
    instance.assigned_to = member_id
    if actual_minutes is not None:
        instance.actual_minutes = actual_minutes
    if completion_notes is not None:
        instance.completion_notes = completion_notes

    task_def = instance.task_definition
    kcs_applied = _apply_kcs_updates(task_def, actual_minutes, kcs_updates)
    deducted_resources = _deduct_consumable_resources(session, space_id, member_id, instance, task_def)

    # Calculate points (+20% chain deadline bonus when parent_instance_id set and completed <= due_at)
    points_earned = int(task_def.base_points)
    bonus_applied = False
    due_utc = ensure_utc(instance.due_at)
    if instance.parent_instance_id is not None and due_utc is not None and completed_at <= due_utc:
        points_earned = int(round(points_earned * 1.20))
        bonus_applied = True

    reason = f"Fullført: {task_def.title}" + (" (+20% kjede-tidsfristbonus)" if bonus_applied else "")
    ledger_entry = RewardLedger(
        id=uuid.uuid4(),
        space_id=space_id,
        member_id=member_id,
        instance_id=instance.id,
        points_delta=points_earned,
        reason=reason[:255],
    )
    session.add(ledger_entry)
    session.flush()

    next_recurrence = _spawn_next_recurrence_if_needed(
        session=session,
        space_id=space_id,
        actor_id=member_id,
        task_def=task_def,
        completed_at=completed_at,
        previous_due_at=instance.due_at,
    )

    optional_set = {uuid.UUID(str(rid)) for rid in (triggered_optional_rules or [])}
    spawned_follow_ups: list[TaskInstance] = []
    sorted_rules = sorted(task_def.follow_up_rules, key=lambda r: (r.sort_order, str(r.id)))

    for rule in sorted_rules:
        if rule.trigger_status != "DONE":
            continue
        if rule.is_optional and rule.id not in optional_set:
            continue

        target_def = session.execute(
            select(TaskDefinition).where(
                TaskDefinition.id == rule.target_task_def_id,
                TaskDefinition.space_id == space_id,
            )
        ).scalar_one_or_none()
        if not target_def:
            continue

        avail_at = completed_at + timedelta(minutes=rule.delay_minutes)
        child_status = "SCHEDULED" if rule.delay_minutes > 0 else "OPEN"
        child_due_at = (
            avail_at + timedelta(minutes=rule.due_window_minutes)
            if rule.due_window_minutes is not None
            else None
        )

        if rule.assignment_mode == "INHERIT_PREVIOUS":
            child_assignee = member_id
            use_target_default = False
        elif rule.assignment_mode == "BOUNTY_POOL":
            child_assignee = None
            use_target_default = False
        else:
            child_assignee = None
            use_target_default = True

        child_inst = create_task_instance(
            session=session,
            space_id=space_id,
            actor_id=member_id,
            task_def=target_def,
            assigned_to=child_assignee,
            use_default_assignment=use_target_default,
            status=child_status,
            available_at=avail_at,
            due_at=child_due_at,
            parent_instance_id=instance.id,
            chain_root_id=instance.chain_root_id or instance.id,
        )
        spawned_follow_ups.append(child_inst)

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=member_id,
        event_type="TASK_INSTANCE_COMPLETED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(task_def.id),
            **_task_def_event_context(task_def),
            "actual_minutes": actual_minutes,
            "points_earned": points_earned,
            "bonus_applied": bonus_applied,
            "kcs_applied": kcs_applied,
            "deducted_resources": deducted_resources,
            "next_recurrence_instance_id": str(next_recurrence.id) if next_recurrence else None,
            "spawned_follow_up_ids": [str(f.id) for f in spawned_follow_ups],
        },
    )
    session.flush()

    return {
        "instance": instance,
        "points_earned": points_earned,
        "bonus_applied": bonus_applied,
        "ledger_entry": ledger_entry,
        "next_recurrence_instance": next_recurrence,
        "spawned_follow_ups": spawned_follow_ups,
        "deducted_resources": deducted_resources,
    }


def snooze_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    actor_id: uuid.UUID,
    new_due_at: datetime | None = None,
    snooze_minutes: int | None = None,
    now: datetime | None = None,
) -> TaskInstance:
    instance = session.execute(
        select(TaskInstance)
        .options(selectinload(TaskInstance.task_definition))
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"Cannot snooze closed TaskInstance '{instance_id}' with status '{instance.status}'")

    now_utc = ensure_utc(now) or datetime.now(timezone.utc)
    if new_due_at is not None:
        target_due = ensure_utc(new_due_at)
    elif snooze_minutes is not None:
        if snooze_minutes < 1:
            raise TaskValidationError("snooze_minutes must be >= 1")
        base_dt = ensure_utc(instance.due_at) or now_utc
        target_due = base_dt + timedelta(minutes=snooze_minutes)
    else:
        target_due = now_utc + timedelta(hours=24)

    instance.due_at = target_due
    instance.status = "SNOOZED"
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_INSTANCE_SNOOZED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(instance.task_def_id),
            **_task_def_event_context(instance.task_definition),
            "due_at": target_due.isoformat() if target_due else None,
        },
    )
    return instance


def skip_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    actor_id: uuid.UUID,
    reason: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Marks instance SKIPPED with 0 points, spawns next ordinary recurrence if configured,
    and explicitly BREAKS all outgoing TaskFollowUpRule chains.
    """
    instance = session.execute(
        select(TaskInstance)
        .options(selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.recurrence_rule))
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"TaskInstance '{instance_id}' is already closed with status '{instance.status}'")

    now_utc = ensure_utc(now) or datetime.now(timezone.utc)
    instance.status = "SKIPPED"
    instance.completed_at = now_utc
    if reason is not None:
        instance.completion_notes = reason
    session.flush()

    next_recurrence = _spawn_next_recurrence_if_needed(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        task_def=instance.task_definition,
        completed_at=now_utc,
        previous_due_at=instance.due_at,
    )

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_INSTANCE_SKIPPED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(instance.task_def_id),
            **_task_def_event_context(instance.task_definition),
            "reason": reason,
            "points_earned": 0,
            "chain_broken": True,
            "next_recurrence_instance_id": str(next_recurrence.id) if next_recurrence else None,
        },
    )
    session.flush()
    return {
        "instance": instance,
        "points_earned": 0,
        "next_recurrence_instance": next_recurrence,
    }


def claim_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    member_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> TaskInstance:
    instance = session.execute(
        select(TaskInstance)
        .options(selectinload(TaskInstance.task_definition))
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"Cannot claim closed TaskInstance '{instance_id}'")

    _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=member_id)
    instance.assigned_to = member_id
    if instance.status == "SNOOZED":
        instance.status = "OPEN"
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_INSTANCE_CLAIMED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(instance.task_def_id),
            **_task_def_event_context(instance.task_definition),
            "assigned_to": str(member_id),
        },
    )
    return instance


def get_member_reward_balance(session: Session, space_id: uuid.UUID, member_id: uuid.UUID) -> int:
    total = session.execute(
        select(func.coalesce(func.sum(RewardLedger.points_delta), 0)).where(
            RewardLedger.space_id == space_id,
            RewardLedger.member_id == member_id,
        )
    ).scalar_one()
    return int(total or 0)


def redeem_rewards(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    member_id: uuid.UUID,
    points: int,
    reason: str,
) -> RewardLedger:
    if points < 1:
        raise TaskValidationError("Redeem points must be >= 1")
    _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=member_id)

    balance = get_member_reward_balance(session, space_id, member_id)
    if balance < points:
        raise TaskValidationError(f"Insufficient reward points: balance is {balance}, requested {points}")

    entry = RewardLedger(
        id=uuid.uuid4(),
        space_id=space_id,
        member_id=member_id,
        instance_id=None,
        points_delta=-points,
        reason=reason.strip()[:255],
    )
    session.add(entry)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="REWARD_REDEEMED",
        payload={
            "ledger_id": str(entry.id),
            "member_id": str(member_id),
            "points_redeemed": points,
            "new_balance": balance - points,
            "reason": entry.reason,
        },
    )
    return entry
