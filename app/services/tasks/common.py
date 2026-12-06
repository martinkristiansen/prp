from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from dateutil.rrule import rrulestr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import Role, User
from app.models.inventory import Container, Item, ItemTemplate
from app.models.tasks import TaskDefinition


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
                select(User.id)
                .join(Role, (Role.id == User.role_id) & (Role.space_id == space_id))
                .where(
                    User.space_id == space_id,
                    Role.name.in_(("OWNER", "MEMBER")),
                )
                .order_by(User.id)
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
