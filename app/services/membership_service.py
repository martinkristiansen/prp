from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import count_effective_active_owners, is_membership_expired, is_membership_guest
from app.core.lifecycle_hooks import dispatch_profile_deactivated
from app.models.identity import MemberProfile, Role, Space, SpaceMembership, UserAccount
from app.schemas.events import (
    MemberProfileCreatedPayload,
    MemberProfileLinkedPayload,
    SpaceMembershipGrantedPayload,
    SpaceMembershipRevokedPayload,
    SpaceMembershipRoleChangedPayload,
)
from app.schemas.memberships import (
    SpaceMembershipGrantInput,
    SpaceMembershipOut,
    SpaceMembershipRevokeInput,
    SpaceMembershipRoleUpdateInput,
    SpaceMembershipsListOut,
)
from app.services.event_service import emit_event
from app.services.identity_service import derive_default_display_name, get_configured_identity_provider
from app.services.people_service import effective_profile_status


class MembershipValidationError(ValueError):
    """Raised when membership request validation fails (400)."""


class MembershipNotFoundError(LookupError):
    """Raised when a SpaceMembership or target entity is not found (404)."""


class MembershipConflictError(RuntimeError):
    """Raised on invariant conflicts such as last-OWNER protection or OD-18 relink guard (409)."""


def _lock_space_row(session: Session, space_id: uuid.UUID) -> Space:
    """
    Serializes membership mutations within a Space using `SELECT ... FOR UPDATE` on PostgreSQL (`PPL-044`).
    """
    stmt = select(Space).where(Space.id == space_id)
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    space = session.execute(stmt).scalar_one_or_none()
    if space is None:
        raise MembershipNotFoundError(f"Space '{space_id}' not found")
    return space


def _count_active_owners(session: Session, space_id: uuid.UUID) -> int:
    return count_effective_active_owners(session, space_id)


def serialize_space_membership(
    session: Session,
    membership: SpaceMembership,
    now_utc: datetime | None = None,
) -> SpaceMembershipOut:
    role = session.execute(
        select(Role).where(Role.id == membership.role_id, Role.space_id == membership.space_id)
    ).scalar_one_or_none()

    account = None
    if membership.user_account_id is not None:
        account = session.execute(
            select(UserAccount).where(UserAccount.id == membership.user_account_id)
        ).scalar_one_or_none()

    profile = session.execute(
        select(MemberProfile).where(
            MemberProfile.space_id == membership.space_id,
            MemberProfile.membership_id == membership.id,
        )
    ).scalar_one_or_none()

    prof_status = effective_profile_status(profile, now_utc) if profile is not None else None
    prof_name = None if (profile is None or prof_status == "ERASED") else profile.display_name

    return SpaceMembershipOut(
        id=membership.id,
        space_id=membership.space_id,
        user_account_id=membership.user_account_id,
        role_name=role.name if role is not None else "MEMBER",
        status=membership.status,
        subject_id=account.subject_id if account is not None else None,
        email=account.email if account is not None else None,
        account_status=account.status if account is not None else None,
        linked_profile_id=profile.id if profile is not None else None,
        linked_profile_display_name=prof_name,
        linked_profile_status=prof_status,
        original_profile_id=membership.original_profile_id,
        created_at=membership.created_at,
        revoked_at=membership.revoked_at,
    )


def list_space_memberships(
    session: Session,
    space_id: uuid.UUID,
    include_revoked: bool = False,
) -> SpaceMembershipsListOut:
    """Lists SpaceMemberships for OWNER-only access management (`PPL-022`, `OD-08`)."""
    now_utc = datetime.now(timezone.utc)
    stmt = (
        select(SpaceMembership)
        .where(SpaceMembership.space_id == space_id)
        .order_by(SpaceMembership.created_at.asc(), SpaceMembership.id.asc())
    )
    if not include_revoked:
        stmt = stmt.where(SpaceMembership.status == "ACTIVE")

    rows = session.execute(stmt).scalars().all()
    return SpaceMembershipsListOut(
        space_id=space_id,
        memberships=[serialize_space_membership(session, m, now_utc) for m in rows],
    )


def grant_space_membership(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: SpaceMembershipGrantInput,
) -> SpaceMembership:
    """
    Grants Space access to a verified external subject (`PPL-022`):
    - Resolves or creates `UserAccount` under server-configured `identity_provider` (`D1`).
    - Creates or reactivates `SpaceMembership` under deterministic `UserAccount -> Space` lock ordering.
    - Links an existing passive `MemberProfile` (enforcing bidirectional `OD-18`) or creates a default `MemberProfile` (`OD-11`).
    """
    now_utc = datetime.now(timezone.utc)
    provider = get_configured_identity_provider()
    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"

    # Global lock order: UserAccount BEFORE Space (prevents deadlock with delete_user_account)
    acct_stmt = select(UserAccount).where(
        UserAccount.identity_provider == provider,
        UserAccount.subject_id == payload.subject_id,
    )
    if is_pg:
        acct_stmt = acct_stmt.with_for_update()
    account = session.execute(acct_stmt).scalar_one_or_none()

    if account is not None:
        if account.status == "ERASED":
            raise MembershipValidationError("Cannot grant Space membership to an ERASED UserAccount")
        if account.status == "SUSPENDED":
            raise MembershipValidationError("Cannot grant Space membership to a SUSPENDED UserAccount")
        if payload.email and not account.email:
            account.email = payload.email
            account.updated_at = now_utc
    else:
        try:
            with session.begin_nested():
                account = UserAccount(
                    id=uuid.uuid4(),
                    identity_provider=provider,
                    subject_id=payload.subject_id,
                    email=payload.email,
                    status="ACTIVE",
                )
                session.add(account)
                session.flush()
        except IntegrityError:
            account = session.execute(acct_stmt).scalar_one_or_none()
            if account is None:
                raise
            if account.status in ("ERASED", "SUSPENDED"):
                raise MembershipValidationError(f"Cannot grant Space membership to a {account.status} UserAccount")

    _lock_space_row(session, space_id)

    role = session.execute(
        select(Role).where(Role.space_id == space_id, Role.name == payload.role_name)
    ).scalar_one_or_none()
    if role is None:
        raise MembershipValidationError(f"Role '{payload.role_name}' is not configured in this Space")

    existing_mem = session.execute(
        select(SpaceMembership).where(
            SpaceMembership.space_id == space_id,
            SpaceMembership.user_account_id == account.id,
        )
    ).scalar_one_or_none()

    if existing_mem is not None:
        if existing_mem.status == "ACTIVE":
            raise MembershipConflictError("This account already has an active membership in this Space")
        # DEC-004 / BUG-004: Reject reactivating a membership whose original profile was ERASED
        if existing_mem.original_profile_id is not None:
            orig_prof = session.execute(
                select(MemberProfile).where(
                    MemberProfile.id == existing_mem.original_profile_id,
                    MemberProfile.space_id == space_id,
                )
            ).scalar_one_or_none()
            if orig_prof is not None and orig_prof.status == "ERASED":
                raise MembershipConflictError(
                    "Cannot reactivate SpaceMembership whose original MemberProfile was ERASED (OD-18)"
                )
        membership = existing_mem
        membership.role_id = role.id
        membership.status = "ACTIVE"
        membership.revoked_at = None
        membership.updated_at = now_utc
        session.flush()
    else:
        membership = SpaceMembership(
            id=uuid.uuid4(),
            space_id=space_id,
            user_account_id=account.id,
            role_id=role.id,
            status="ACTIVE",
        )
        session.add(membership)
        session.flush()

    # Link specified passive profile or ensure default MemberProfile (OD-11, OD-18, DEC-001, DEC-004)
    linked_profile: MemberProfile | None = None
    if payload.link_profile_id is not None:
        prof_stmt = select(MemberProfile).where(
            MemberProfile.id == payload.link_profile_id,
            MemberProfile.space_id == space_id,
        )
        if is_pg:
            prof_stmt = prof_stmt.with_for_update()
        target_profile = session.execute(prof_stmt).scalar_one_or_none()
        if target_profile is None:
            raise MembershipNotFoundError(
                f"MemberProfile '{payload.link_profile_id}' not found in space '{space_id}'"
            )
        if target_profile.status == "ERASED":
            raise MembershipValidationError("Cannot link an ERASED MemberProfile")
        if target_profile.status == "ARCHIVED":
            raise MembershipValidationError("Cannot link an ARCHIVED MemberProfile")
        if effective_profile_status(target_profile, now_utc) == "EXPIRED":
            raise MembershipValidationError("Cannot link an EXPIRED GUEST MemberProfile")
        if role.name == "OWNER" and target_profile.profile_kind == "GUEST":
            raise MembershipValidationError("Cannot grant OWNER role to a temporary GUEST MemberProfile")
        if target_profile.membership_id is not None and target_profile.membership_id != membership.id:
            raise MembershipConflictError("MemberProfile is already linked to another membership")
        if (
            membership.original_profile_id is not None
            and membership.original_profile_id != target_profile.id
        ):
            raise MembershipConflictError(
                "Membership cannot be relinked to a different MemberProfile (one-human-per-membership invariant)"
            )
        prior_owner = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.space_id == space_id,
                SpaceMembership.original_profile_id == target_profile.id,
                SpaceMembership.id != membership.id,
            )
        ).scalar_one_or_none()
        if prior_owner is not None:
            raise MembershipConflictError(
                "MemberProfile was previously bound to another SpaceMembership and cannot be transferred (OD-18)"
            )
        current_linked = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == space_id,
                MemberProfile.membership_id == membership.id,
            )
        ).scalar_one_or_none()
        if current_linked is not None and current_linked.id != target_profile.id:
            raise MembershipConflictError("Membership is already linked to another MemberProfile")

        target_profile.membership_id = membership.id
        target_profile.updated_at = now_utc
        if membership.original_profile_id is None:
            membership.original_profile_id = target_profile.id
        if target_profile.profile_kind == "GUEST" and target_profile.expires_at is not None:
            membership.access_expires_at = target_profile.expires_at
            membership.updated_at = now_utc
        session.flush()
        linked_profile = target_profile

        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="MEMBER_PROFILE_LINKED",
            payload=MemberProfileLinkedPayload(
                profile_id=str(target_profile.id),
                membership_id=str(membership.id),
            ).model_dump(),
        )
    else:
        existing_profile = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == space_id,
                MemberProfile.membership_id == membership.id,
            )
        ).scalar_one_or_none()
        if existing_profile is not None:
            linked_profile = existing_profile
        elif membership.original_profile_id is not None:
            # BUG-011: Deliberately unlinked profile — do NOT silently re-link or create a duplicate profile
            linked_profile = None
        else:
            fallback_label = "Owner" if role.name == "OWNER" else ("Viewer" if role.name == "VIEWER" else "Member")
            resolved_name = (payload.display_name or "").strip()[:100] or derive_default_display_name(
                account.email, fallback=fallback_label
            )
            linked_profile = MemberProfile(
                id=uuid.uuid4(),
                space_id=space_id,
                membership_id=membership.id,
                display_name=resolved_name,
                profile_kind="RESIDENT",
                eligible_for_rotation=(role.name != "VIEWER"),
                status="ACTIVE",
            )
            session.add(linked_profile)
            session.flush()
            membership.original_profile_id = linked_profile.id
            session.flush()
            emit_event(
                session=session,
                space_id=space_id,
                actor_id=actor_id,
                event_type="MEMBER_PROFILE_CREATED",
                payload=MemberProfileCreatedPayload(
                    profile_id=str(linked_profile.id),
                    profile_kind=linked_profile.profile_kind,
                    is_linked=True,
                    has_expires_at=False,
                ).model_dump(),
            )

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="SPACE_MEMBERSHIP_GRANTED",
        payload=SpaceMembershipGrantedPayload(
            membership_id=str(membership.id),
            role_name=role.name,
            linked_profile_id=str(linked_profile.id) if linked_profile is not None else None,
        ).model_dump(),
    )
    return membership


def change_membership_role(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: SpaceMembershipRoleUpdateInput,
) -> SpaceMembership:
    """
    Changes an active membership's role with serialized last-OWNER protection (`PPL-022`, `PPL-044`).
    """
    _lock_space_row(session, space_id)

    membership = session.execute(
        select(SpaceMembership).where(
            SpaceMembership.id == membership_id,
            SpaceMembership.space_id == space_id,
        )
    ).scalar_one_or_none()
    if membership is None:
        raise MembershipNotFoundError(f"SpaceMembership '{membership_id}' not found in space '{space_id}'")
    if membership.status != "ACTIVE":
        raise MembershipValidationError("Cannot change role of a REVOKED SpaceMembership")

    current_role = session.execute(
        select(Role).where(Role.id == membership.role_id, Role.space_id == space_id)
    ).scalar_one_or_none()
    target_role = session.execute(
        select(Role).where(Role.space_id == space_id, Role.name == payload.role_name)
    ).scalar_one_or_none()
    if target_role is None:
        raise MembershipValidationError(f"Role '{payload.role_name}' is not configured in this Space")

    prev_role_name = current_role.name if current_role is not None else "MEMBER"
    if prev_role_name == target_role.name:
        return membership

    if target_role.name == "OWNER":
        acct = (
            session.execute(select(UserAccount).where(UserAccount.id == membership.user_account_id)).scalar_one_or_none()
            if membership.user_account_id is not None
            else None
        )
        if acct is None or acct.status != "ACTIVE":
            raise MembershipValidationError("Cannot promote a SUSPENDED or inactive UserAccount to OWNER")
        linked_prof = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == space_id,
                MemberProfile.membership_id == membership.id,
            )
        ).scalar_one_or_none()
        if is_membership_guest(membership, linked_prof) or is_membership_expired(membership, linked_prof):
            raise MembershipValidationError("Cannot promote a temporary or expired GUEST membership to OWNER")
        if linked_prof is not None and linked_prof.status in ("ARCHIVED", "ERASED"):
            raise MembershipValidationError(f"Cannot promote a membership with {linked_prof.status} profile to OWNER")

    if prev_role_name == "OWNER" and target_role.name != "OWNER":
        if _count_active_owners(session, space_id) <= 1:
            raise MembershipConflictError("Cannot demote the last active OWNER of this Space")

    membership.role_id = target_role.id
    membership.updated_at = datetime.now(timezone.utc)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="SPACE_MEMBERSHIP_ROLE_CHANGED",
        payload=SpaceMembershipRoleChangedPayload(
            membership_id=str(membership.id),
            previous_role_name=prev_role_name,
            new_role_name=target_role.name,
        ).model_dump(),
    )
    return membership


def revoke_space_membership(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: SpaceMembershipRevokeInput,
) -> SpaceMembership:
    """
    Revokes Space access with serialized last-OWNER protection (`PPL-044`) and explicit
    profile outcome (`OD-04`: `ARCHIVED` vs `KEEP_PASSIVE`).
    """
    _lock_space_row(session, space_id)
    now_utc = datetime.now(timezone.utc)

    membership = session.execute(
        select(SpaceMembership).where(
            SpaceMembership.id == membership_id,
            SpaceMembership.space_id == space_id,
        )
    ).scalar_one_or_none()
    if membership is None:
        raise MembershipNotFoundError(f"SpaceMembership '{membership_id}' not found in space '{space_id}'")
    if membership.status != "ACTIVE":
        raise MembershipConflictError("SpaceMembership is already revoked")

    current_role = session.execute(
        select(Role).where(Role.id == membership.role_id, Role.space_id == space_id)
    ).scalar_one_or_none()
    if current_role is not None and current_role.name == "OWNER":
        if _count_active_owners(session, space_id) <= 1:
            raise MembershipConflictError("Cannot revoke the last active OWNER of this Space")

    membership.status = "REVOKED"
    membership.revoked_at = now_utc
    membership.updated_at = now_utc
    session.flush()

    linked_profile = session.execute(
        select(MemberProfile).where(
            MemberProfile.space_id == space_id,
            MemberProfile.membership_id == membership.id,
        )
    ).scalar_one_or_none()

    if linked_profile is not None:
        if membership.original_profile_id is None:
            membership.original_profile_id = linked_profile.id
        if payload.profile_outcome == "ARCHIVED":
            if linked_profile.status not in ("ARCHIVED", "ERASED"):
                linked_profile.status = "ARCHIVED"
                linked_profile.archived_at = now_utc
                linked_profile.updated_at = now_utc
                session.flush()
                dispatch_profile_deactivated(session, space_id, linked_profile.id, reason="REVOKED")
        else:
            # KEEP_PASSIVE: unlink login membership while keeping active household participant
            linked_profile.membership_id = None
            linked_profile.updated_at = now_utc
            session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="SPACE_MEMBERSHIP_REVOKED",
        payload=SpaceMembershipRevokedPayload(
            membership_id=str(membership.id),
            profile_outcome=payload.profile_outcome,
        ).model_dump(),
    )
    return membership
