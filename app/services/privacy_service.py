from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.lifecycle_hooks import dispatch_profile_erased
from app.models.identity import MemberProfile, Role, Space, SpaceMembership
from app.models.tasks import RewardLedger, TaskInstance
from app.schemas.events import MemberProfileErasedPayload
from app.services.event_service import emit_event


def erase_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> MemberProfile:
    """
    Irreversibly erases Space-local PII on `MemberProfile` (`PPL-042`, `OD-05`):
    - Clears `display_name = None`, `household_role = None`, `eligible_for_rotation = False`
    - Sets `status = 'ERASED'` and `erased_at = now`
    - Runs synchronous `ProfileLifecycleHook.on_profile_erased` in the same transaction
    - Emits pseudonymous `MEMBER_PROFILE_ERASED` audit event (zero PII)
    - Never mutates append-only `events` or `reward_ledger`.
    """
    profile = session.execute(
        select(MemberProfile).where(
            MemberProfile.id == profile_id,
            MemberProfile.space_id == space_id,
        )
    ).scalar_one_or_none()
    if profile is None:
        raise LookupError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    if profile.status == "ERASED":
        raise ValueError(f"MemberProfile '{profile_id}' is already erased")

    previous_status = profile.status
    now_utc = datetime.now(timezone.utc)
    profile.display_name = None
    profile.household_role = None
    profile.eligible_for_rotation = False
    profile.status = "ERASED"
    profile.erased_at = now_utc
    profile.updated_at = now_utc
    session.flush()

    dispatch_profile_erased(session, space_id, profile.id)

    payload = MemberProfileErasedPayload(
        profile_id=str(profile.id),
        previous_status=previous_status,
    ).model_dump()
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEMBER_PROFILE_ERASED",
        payload=payload,
    )
    return profile


def export_member_profile_data(
    session: Session,
    space_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> dict:
    """
    Self-service structured JSON export for a single `MemberProfile` (`PPL-042`, `OD-20`).
    Strictly excludes other Space members' personal data and includes an honest retention notice.
    """
    profile = session.execute(
        select(MemberProfile).where(
            MemberProfile.id == profile_id,
            MemberProfile.space_id == space_id,
        )
    ).scalar_one_or_none()
    if profile is None:
        raise LookupError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    space = session.execute(select(Space).where(Space.id == space_id)).scalar_one_or_none()

    membership_info = None
    if profile.membership_id is not None:
        mem = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.id == profile.membership_id,
                SpaceMembership.space_id == space_id,
            )
        ).scalar_one_or_none()
        if mem is not None:
            role = session.execute(
                select(Role).where(Role.id == mem.role_id, Role.space_id == space_id)
            ).scalar_one_or_none()
            membership_info = {
                "membership_id": str(mem.id),
                "role_name": role.name if role else None,
                "status": mem.status,
                "created_at": mem.created_at.isoformat() if mem.created_at else None,
                "revoked_at": mem.revoked_at.isoformat() if mem.revoked_at else None,
            }

    task_conds = [TaskInstance.assigned_profile_id == profile.id]
    if profile.membership_id is not None:
        task_conds.append(TaskInstance.assigned_to == profile.membership_id)
    tasks = session.execute(
        select(TaskInstance)
        .where(TaskInstance.space_id == space_id, or_(*task_conds))
        .order_by(TaskInstance.created_at.desc())
    ).scalars().all()

    ledger_conds = [RewardLedger.member_profile_id == profile.id]
    if profile.membership_id is not None:
        ledger_conds.append(RewardLedger.member_id == profile.membership_id)
    ledger_rows = session.execute(
        select(RewardLedger)
        .where(RewardLedger.space_id == space_id, or_(*ledger_conds))
        .order_by(RewardLedger.created_at.desc())
    ).scalars().all()

    return {
        "export_version": "1.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "space": {
            "id": str(space_id),
            "name": space.name if space else None,
        },
        "profile": {
            "id": str(profile.id),
            "display_name": profile.display_name,
            "profile_kind": profile.profile_kind,
            "household_role": profile.household_role,
            "eligible_for_rotation": bool(profile.eligible_for_rotation),
            "status": profile.status,
            "expires_at": profile.expires_at.isoformat() if profile.expires_at else None,
            "created_at": profile.created_at.isoformat() if profile.created_at else None,
            "archived_at": profile.archived_at.isoformat() if profile.archived_at else None,
            "erased_at": profile.erased_at.isoformat() if profile.erased_at else None,
        },
        "membership": membership_info,
        "assigned_tasks": [
            {
                "instance_id": str(t.id),
                "task_def_id": str(t.task_def_id),
                "status": t.status,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in tasks
        ],
        "reward_ledger": [
            {
                "id": str(r.id),
                "points_delta": r.points_delta,
                "reason_code": r.reason_code,
                "reason": r.reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in ledger_rows
        ],
        "privacy_notice": (
            "This self-service JSON export contains only this profile's Space-local data and excludes other "
            "household members' personal data. Append-only audit events and reward ledger entries are never "
            "rewritten on erasure; erased profile names resolve as 'Former member' in the UI, and historical "
            "database backups expire according to BACKUP_RETENTION_DAYS (default 14 days)."
        ),
    }
