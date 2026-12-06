from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.authorization import count_effective_active_owners
from app.core.lifecycle_hooks import dispatch_profile_deactivated, dispatch_profile_erased
from app.models.identity import MemberProfile, Role, Space, SpaceMembership, UserAccount
from app.models.tasks import RewardLedger, TaskInstance
from app.schemas.events import (
    MemberProfileErasedPayload,
    SpaceMembershipRevokedPayload,
    UserAccountStatusChangedPayload,
)
from app.services.event_service import emit_event


class AccountDeletionConflictError(RuntimeError):
    """Raised when self-requested account deletion is blocked by sole-OWNER invariant (409)."""


def erase_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    profile_id: uuid.UUID,
    revoke_linked_membership: bool | None = None,
) -> MemberProfile:
    """
    Irreversibly erases Space-local PII on `MemberProfile` (`PPL-042`, `OD-05`, `DEC-003`):
    - Clears `display_name = None`, `household_role = None`, `eligible_for_rotation = False`,
      `expires_at = None`, `membership_id = None`
    - Idempotent on already-`ERASED` profiles (`200 OK`, no duplicate events)
    - Revokes linked `SpaceMembership` for `GUEST` profiles or self-erasure (guarded by sole-OWNER 409)
    - Runs synchronous `ProfileLifecycleHook.on_profile_erased` in the same transaction
    - Emits pseudonymous `MEMBER_PROFILE_ERASED` audit event (zero PII)
    - Never mutates append-only `events` or `reward_ledger`.
    """
    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"

    space_stmt = select(Space).where(Space.id == space_id)
    if is_pg:
        space_stmt = space_stmt.with_for_update()
    session.execute(space_stmt).scalar_one_or_none()

    prof_stmt = select(MemberProfile).where(
        MemberProfile.id == profile_id,
        MemberProfile.space_id == space_id,
    )
    if is_pg:
        prof_stmt = prof_stmt.with_for_update()
    profile = session.execute(prof_stmt).scalar_one_or_none()
    if profile is None:
        raise LookupError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    # Idempotent no-op per 05_PROFILE_LIFECYCLE.md:120 & DEC-003
    if profile.status == "ERASED":
        return profile

    previous_status = profile.status
    now_utc = datetime.now(timezone.utc)
    linked_membership_id = profile.membership_id
    was_guest = profile.profile_kind == "GUEST"
    is_self = linked_membership_id is not None and linked_membership_id == actor_id

    if linked_membership_id is not None:
        mem_stmt = select(SpaceMembership).where(
            SpaceMembership.id == linked_membership_id,
            SpaceMembership.space_id == space_id,
        )
        if is_pg:
            mem_stmt = mem_stmt.with_for_update(of=SpaceMembership)
        mem = session.execute(mem_stmt).scalar_one_or_none()
        if mem is not None:
            if mem.original_profile_id is None:
                mem.original_profile_id = profile.id
            if was_guest and profile.expires_at is not None and mem.access_expires_at is None:
                mem.access_expires_at = profile.expires_at

            should_revoke = (was_guest or is_self) if revoke_linked_membership is None else revoke_linked_membership
            if should_revoke and mem.status == "ACTIVE":
                role = session.execute(
                    select(Role).where(Role.id == mem.role_id, Role.space_id == space_id)
                ).scalar_one_or_none()
                if role is not None and role.name == "OWNER":
                    if count_effective_active_owners(session, space_id) <= 1:
                        raise AccountDeletionConflictError(
                            "Cannot erase profile while you are the sole active OWNER of this Space. "
                            "Transfer ownership or promote another OWNER first."
                        )
                mem.status = "REVOKED"
                mem.revoked_at = now_utc
                mem.updated_at = now_utc
                session.flush()
                emit_event(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    event_type="SPACE_MEMBERSHIP_REVOKED",
                    payload=SpaceMembershipRevokedPayload(
                        membership_id=str(mem.id),
                        profile_outcome="ERASED",
                    ).model_dump(),
                )

    profile.display_name = None
    profile.household_role = None
    profile.eligible_for_rotation = False
    profile.expires_at = None
    profile.membership_id = None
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

    tasks = session.execute(
        select(TaskInstance)
        .where(
            TaskInstance.space_id == space_id,
            TaskInstance.assigned_profile_id == profile.id,
        )
        .order_by(TaskInstance.created_at.desc())
    ).scalars().all()

    ledger_rows = session.execute(
        select(RewardLedger)
        .where(
            RewardLedger.space_id == space_id,
            RewardLedger.member_profile_id == profile.id,
        )
        .order_by(RewardLedger.created_at.desc())
    ).scalars().all()

    from app.services.people_service import effective_profile_status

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
            "status": effective_profile_status(profile),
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


def delete_user_account(
    session: Session,
    user_account_id: uuid.UUID,
    erase_linked_profiles: bool = True,
) -> dict:
    """
    Self-requested account deletion (`OD-05`):
    - Acquires Space row locks in deterministic `space_id` order on PostgreSQL.
    - Blocks (`409 Conflict`) if the account is the sole active `OWNER` of any Space.
    - Revokes all SpaceMemberships, erases (or archives) linked MemberProfiles,
      scrubs `UserAccount` (`status='ERASED'`, `subject_id=None`, `email=None`),
      and never mutates append-only `events` or `reward_ledger`.
    """
    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"

    # Global lock order: UserAccount FIRST, then Space rows ordered by id ASC (RISK-001)
    acct_stmt = select(UserAccount).where(UserAccount.id == user_account_id)
    if is_pg:
        acct_stmt = acct_stmt.with_for_update()
    account = session.execute(acct_stmt).scalar_one_or_none()
    if account is None:
        raise LookupError(f"UserAccount '{user_account_id}' not found")
    if account.status == "ERASED":
        raise ValueError("UserAccount is already erased")

    initial_memberships = session.execute(
        select(SpaceMembership)
        .where(SpaceMembership.user_account_id == account.id)
        .order_by(SpaceMembership.space_id.asc(), SpaceMembership.id.asc())
    ).scalars().all()

    # Deterministic Space lock order to prevent cross-Space deadlocks
    space_ids = sorted({m.space_id for m in initial_memberships})
    for sid in space_ids:
        stmt = select(Space).where(Space.id == sid)
        if is_pg:
            stmt = stmt.with_for_update()
        session.execute(stmt).scalar_one_or_none()

    # Re-query memberships AFTER acquiring UserAccount + Space locks to eliminate TOCTOU (RISK-001)
    memberships = session.execute(
        select(SpaceMembership)
        .where(SpaceMembership.user_account_id == account.id)
        .order_by(SpaceMembership.space_id.asc(), SpaceMembership.id.asc())
        .execution_options(populate_existing=True)
    ).scalars().all()

    # Sole-OWNER guard across all Spaces where this account holds an ACTIVE OWNER membership (BUG-006)
    for mem in memberships:
        if mem.status != "ACTIVE":
            continue
        role = session.execute(
            select(Role).where(Role.id == mem.role_id, Role.space_id == mem.space_id)
        ).scalar_one_or_none()
        if role is not None and role.name == "OWNER":
            if count_effective_active_owners(session, mem.space_id) <= 1:
                raise AccountDeletionConflictError(
                    "Cannot delete account while you are the sole active OWNER of a Space. "
                    "Transfer ownership or promote another OWNER first."
                )

    now_utc = datetime.now(timezone.utc)
    previous_account_status = account.status
    revoked_count = 0
    erased_profiles_count = 0

    for mem in memberships:
        was_active = mem.status == "ACTIVE"
        if was_active:
            mem.status = "REVOKED"
            mem.revoked_at = now_utc
            mem.updated_at = now_utc
            revoked_count += 1

        linked_profile = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == mem.space_id,
                MemberProfile.membership_id == mem.id,
            )
        ).scalar_one_or_none()

        if linked_profile is not None and linked_profile.status != "ERASED":
            if erase_linked_profiles:
                erase_member_profile(
                    session,
                    mem.space_id,
                    mem.id,
                    linked_profile.id,
                    revoke_linked_membership=False,
                )
                erased_profiles_count += 1
            elif linked_profile.status != "ARCHIVED":
                linked_profile.status = "ARCHIVED"
                linked_profile.archived_at = now_utc
                linked_profile.updated_at = now_utc
                session.flush()
                dispatch_profile_deactivated(session, mem.space_id, linked_profile.id, reason="ACCOUNT_DELETED")

        if was_active:
            emit_event(
                session=session,
                space_id=mem.space_id,
                actor_id=mem.id,
                event_type="SPACE_MEMBERSHIP_REVOKED",
                payload=SpaceMembershipRevokedPayload(
                    membership_id=str(mem.id),
                    profile_outcome="ERASED" if erase_linked_profiles else "ARCHIVED",
                ).model_dump(),
            )
        emit_event(
            session=session,
            space_id=mem.space_id,
            actor_id=mem.id,
            event_type="USER_ACCOUNT_STATUS_CHANGED",
            payload=UserAccountStatusChangedPayload(
                user_account_id=str(account.id),
                previous_status=previous_account_status,
                new_status="ERASED",
            ).model_dump(),
        )

        mem.user_account_id = None
        mem.updated_at = now_utc

    account.status = "ERASED"
    account.subject_id = None
    account.email = None
    account.deleted_at = now_utc
    account.updated_at = now_utc
    session.flush()

    return {
        "status": "erased",
        "user_account_id": str(account.id),
        "revoked_memberships": revoked_count,
        "erased_profiles": erased_profiles_count,
    }
