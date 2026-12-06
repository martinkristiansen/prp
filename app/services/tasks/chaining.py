from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from dateutil.rrule import rrulestr
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.identity import Space
from app.models.tasks import RecurrenceRule, TaskDefinition, TaskFollowUpRule, TaskInstance
from app.services.event_service import emit_event
from app.services.tasks.common import TaskCycleValidationError, TaskNotFoundError, ensure_utc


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

    # RISK-001: Lock Space row on PG before DAG cycle DFS to prevent concurrent A->B / B->A cycles
    space_stmt = select(Space.id).where(Space.id == space_id)
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        space_stmt = space_stmt.with_for_update()
    session.execute(space_stmt).scalar_one_or_none()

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
            # RISK-001: Atomic conditional update prevents resurrecting concurrently DONE/SKIPPED tasks
            res = session.execute(
                update(TaskInstance)
                .where(
                    TaskInstance.id == inst.id,
                    TaskInstance.space_id == space_id,
                    TaskInstance.status == "SCHEDULED",
                )
                .values(status="OPEN")
            )
            if res.rowcount != 1:
                continue
            session.refresh(inst)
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
        raw_rule = rule.rrule_string.strip()
        # DISC-007: Support both UTC-aware (UNTIL=...Z) and naive RFC 5545 RRULE strings without 500 ValueError
        try:
            rrule_obj = rrulestr(raw_rule, dtstart=anchor)
            next_dt = rrule_obj.after(anchor, inc=False)
            return ensure_utc(next_dt)
        except ValueError:
            anchor_naive = anchor.replace(tzinfo=None)
            rrule_obj = rrulestr(raw_rule, dtstart=anchor_naive)
            next_naive = rrule_obj.after(anchor_naive, inc=False)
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
    from app.services.tasks.executions import create_task_instance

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
