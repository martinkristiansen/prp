from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from dateutil.rrule import rrulestr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import MemberProfile, SpaceMembership
from app.models.inventory import Container, Item, ItemTemplate
from app.models.tasks import TaskDefinition


class TaskValidationError(ValueError):
    """Raised when task domain validation fails (400/422)."""


class TaskPermissionError(PermissionError):
    """Raised when delegated task/reward authorization fails (403)."""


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
            select(SpaceMembership.id).where(
                SpaceMembership.id == assignee_id,
                SpaceMembership.space_id == space_id,
                SpaceMembership.status == "ACTIVE",
            )
        ).scalar_one_or_none()
        if not member:
            raise TaskValidationError(f"Active SpaceMembership '{assignee_id}' not found in space '{space_id}'")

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
        raw = rrule_string.strip()
        try:
            rrulestr(raw, dtstart=datetime(2026, 1, 1, tzinfo=timezone.utc))
        except ValueError:
            try:
                rrulestr(raw, dtstart=datetime(2026, 1, 1))
            except Exception as exc:
                raise TaskValidationError(f"Invalid RFC 5545 rrule_string '{rrule_string}': {exc}") from exc
        except Exception as exc:
            raise TaskValidationError(f"Invalid RFC 5545 rrule_string '{rrule_string}': {exc}") from exc
    elif mode == "FLOATING":
        if interval_days is None or interval_days < 1:
            raise TaskValidationError("interval_days (>= 1) is required when recurrence mode is FLOATING")


def validate_active_profile(
    session: Session,
    space_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> MemberProfile:
    """
    Validates that `profile_id` exists in `space_id`, has effective status `ACTIVE` (`OD-21`),
    and if linked to a `SpaceMembership`, that the membership is `ACTIVE` and unexpired (`BUG-010`).
    """
    from app.core.authorization import is_membership_expired
    from app.services.people_service import effective_profile_status

    profile = session.execute(
        select(MemberProfile).where(
            MemberProfile.id == profile_id,
            MemberProfile.space_id == space_id,
        )
    ).scalar_one_or_none()
    if profile is None:
        raise TaskValidationError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")
    eff = effective_profile_status(profile)
    if eff != "ACTIVE":
        raise TaskValidationError(f"MemberProfile '{profile_id}' is not active (status={eff})")
    if profile.membership_id is not None:
        mem = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.id == profile.membership_id,
                SpaceMembership.space_id == space_id,
            )
        ).scalar_one_or_none()
        if mem is None or mem.status != "ACTIVE":
            raise TaskValidationError(f"Linked SpaceMembership for MemberProfile '{profile_id}' is not active")
        if is_membership_expired(mem, profile):
            raise TaskValidationError(f"MemberProfile '{profile_id}' guest access has expired")
    return profile


def resolve_active_participation_profile(
    session: Session,
    space_id: uuid.UUID,
    *,
    profile_id: uuid.UUID | None = None,
    membership_id: uuid.UUID | None = None,
) -> MemberProfile:
    """
    Normalizes either a canonical `MemberProfile.id` or a legacy `SpaceMembership.id`
    into a validated active `MemberProfile` (`BUG-010`). Equivalent identifiers always
    produce identical validation outcomes.
    """
    if profile_id is not None:
        return validate_active_profile(session, space_id, profile_id)
    if membership_id is not None:
        mem = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.id == membership_id,
                SpaceMembership.space_id == space_id,
                SpaceMembership.status == "ACTIVE",
            )
        ).scalar_one_or_none()
        if mem is None:
            raise TaskValidationError(f"Active SpaceMembership '{membership_id}' not found in space '{space_id}'")
        prof = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == space_id,
                MemberProfile.membership_id == mem.id,
            )
        ).scalar_one_or_none()
        if prof is None:
            raise TaskValidationError(f"SpaceMembership '{membership_id}' has no linked MemberProfile in this space")
        return validate_active_profile(session, space_id, prof.id)
    raise TaskValidationError("Either profile_id or membership_id must be provided")


def resolve_assignee_profile_for_definition(
    session: Session,
    space_id: uuid.UUID,
    task_def: TaskDefinition,
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """
    Resolves `(assigned_user_id, assigned_profile_id)` for a new TaskInstance (`PPL-030`, `OD-09`):
    - BOUNTY_POOL -> (None, None)
    - DIRECT -> uses `default_assignee_profile_id` (supporting passive profiles!) or falls back to `default_assignee_id`
    - ROUND_ROBIN -> rotates across effective-ACTIVE `MemberProfile`s with `eligible_for_rotation=True`.
    """
    from app.services.people_service import effective_profile_status

    mode = (task_def.default_assignment_mode or "BOUNTY_POOL").upper()
    if mode == "BOUNTY_POOL":
        return None, None

    if mode == "DIRECT":
        if task_def.default_assignee_profile_id is not None:
            prof = session.execute(
                select(MemberProfile).where(
                    MemberProfile.id == task_def.default_assignee_profile_id,
                    MemberProfile.space_id == space_id,
                )
            ).scalar_one_or_none()
            if prof is not None and effective_profile_status(prof) == "ACTIVE":
                return prof.membership_id, prof.id
            return None, None
        return None, None

    if mode == "ROUND_ROBIN":
        profiles = list(
            session.execute(
                select(MemberProfile)
                .where(
                    MemberProfile.space_id == space_id,
                    MemberProfile.status == "ACTIVE",
                )
                .order_by(MemberProfile.id)
            ).scalars().all()
        )
        eligible = [
            p for p in profiles if p.eligible_for_rotation and effective_profile_status(p) == "ACTIVE"
        ]
        if not eligible:
            return None, None
        eligible_ids = [p.id for p in eligible]
        last_pid = task_def.last_assigned_profile_id
        if last_pid in eligible_ids:
            next_idx = (eligible_ids.index(last_pid) + 1) % len(eligible_ids)
        else:
            next_idx = 0
        chosen_prof = eligible[next_idx]
        task_def.last_assigned_profile_id = chosen_prof.id
        return chosen_prof.membership_id, chosen_prof.id

    return None, None


def resolve_assignee_for_definition(
    session: Session,
    space_id: uuid.UUID,
    task_def: TaskDefinition,
) -> uuid.UUID | None:
    """Backward-compatible wrapper returning the resolved membership/user UUID (if linked)."""
    user_id, _prof_id = resolve_assignee_profile_for_definition(session, space_id, task_def)
    return user_id
