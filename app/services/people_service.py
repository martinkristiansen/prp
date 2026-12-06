from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.lifecycle_hooks import dispatch_profile_deactivated
from app.models.identity import MemberProfile, Role, Space, SpaceMembership
from app.schemas.events import (
    MemberProfileArchivedPayload,
    MemberProfileCreatedPayload,
    MemberProfileLinkedPayload,
    MemberProfileUnlinkedPayload,
    MemberProfileUpdatedPayload,
)
from app.schemas.people import (
    MemberProfileCreateInput,
    MemberProfileDirectoryOut,
    MemberProfileUpdateInput,
    PeopleDirectoryOut,
)
from app.services.event_service import emit_event
from app.services.identity_service import derive_default_display_name


class PeopleValidationError(ValueError):
    """Raised when People domain validation fails (400)."""


class PeopleNotFoundError(LookupError):
    """Raised when a MemberProfile is not found in the active space (404)."""


class PeoplePermissionError(PermissionError):
    """Raised when the caller lacks permission for a People operation (403)."""


class PeopleConflictError(RuntimeError):
    """Raised on linking or relinking invariant conflicts (409)."""


def _lock_space_row(session: Session, space_id: uuid.UUID) -> None:
    stmt = select(Space).where(Space.id == space_id)
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    session.execute(stmt).scalar_one_or_none()


def _load_profile_for_update(
    session: Session,
    space_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> MemberProfile | None:
    stmt = select(MemberProfile).where(
        MemberProfile.id == profile_id,
        MemberProfile.space_id == space_id,
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    return session.execute(stmt).scalar_one_or_none()


def effective_profile_status(profile: MemberProfile, now_utc: datetime | None = None) -> str:
    """
    Enforces lazy validation-time guest expiration (`OD-21`) without requiring background cron jobs.
    """
    now = now_utc or datetime.now(timezone.utc)
    if (
        profile.profile_kind == "GUEST"
        and profile.status == "ACTIVE"
        and profile.expires_at is not None
    ):
        exp = profile.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now:
            return "EXPIRED"
    return profile.status


def serialize_member_profile(
    session: Session,
    profile: MemberProfile,
    now_utc: datetime | None = None,
) -> MemberProfileDirectoryOut:
    eff_status = effective_profile_status(profile, now_utc)
    is_linked = False
    role_name: str | None = None
    if profile.membership_id is not None:
        mem = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.id == profile.membership_id,
                SpaceMembership.space_id == profile.space_id,
            )
        ).scalar_one_or_none()
        if mem is not None:
            is_linked = mem.status == "ACTIVE"
            role = session.execute(
                select(Role).where(Role.id == mem.role_id, Role.space_id == profile.space_id)
            ).scalar_one_or_none()
            role_name = role.name if role else None

    return MemberProfileDirectoryOut(
        id=profile.id,
        space_id=profile.space_id,
        membership_id=profile.membership_id,
        display_name=None if eff_status == "ERASED" else profile.display_name,
        profile_kind=profile.profile_kind,
        household_role=profile.household_role,
        eligible_for_rotation=bool(profile.eligible_for_rotation),
        status=eff_status,
        is_linked=is_linked,
        expires_at=profile.expires_at,
        role_name=role_name,
    )


def list_space_people(
    session: Session,
    space_id: uuid.UUID,
    include_inactive: bool = False,
) -> PeopleDirectoryOut:
    """
    Read-only core platform People directory for `space_id` (`PPL-021`, `OD-08`).
    Never leaks `email` or `subject_id`. Works even when optional modules (`tasks`, `food`) are disabled.
    """
    now_utc = datetime.now(timezone.utc)

    roles = session.execute(
        select(Role).where(Role.space_id == space_id)
    ).scalars().all()
    role_name_by_id = {r.id: r.name for r in roles}

    memberships = session.execute(
        select(SpaceMembership).where(SpaceMembership.space_id == space_id)
    ).scalars().all()
    membership_by_id = {m.id: m for m in memberships}

    profiles = session.execute(
        select(MemberProfile)
        .where(MemberProfile.space_id == space_id)
        .order_by(MemberProfile.created_at.asc(), MemberProfile.id.asc())
    ).scalars().all()

    people_out: list[MemberProfileDirectoryOut] = []
    actor_display_names: dict[str, str | None] = {}
    covered_membership_ids: set[uuid.UUID] = set()

    for prof in profiles:
        eff_status = effective_profile_status(prof, now_utc)
        mem = membership_by_id.get(prof.membership_id) if prof.membership_id is not None else None
        is_linked = mem is not None and mem.status == "ACTIVE"
        role_name = role_name_by_id.get(mem.role_id) if mem is not None else None

        if prof.membership_id is not None:
            covered_membership_ids.add(prof.membership_id)
            actor_display_names[str(prof.membership_id)] = (
                None if eff_status == "ERASED" else prof.display_name
            )

        if not include_inactive and eff_status != "ACTIVE":
            continue

        people_out.append(
            MemberProfileDirectoryOut(
                id=prof.id,
                space_id=prof.space_id,
                membership_id=prof.membership_id,
                display_name=None if eff_status == "ERASED" else prof.display_name,
                profile_kind=prof.profile_kind,
                household_role=prof.household_role,
                eligible_for_rotation=bool(prof.eligible_for_rotation),
                status=eff_status,
                is_linked=is_linked,
                expires_at=prof.expires_at,
                role_name=role_name,
            )
        )

    profile_by_id = {p.id: p for p in profiles}
    for mem in memberships:
        if mem.id not in covered_membership_ids:
            orig_name: str | None = None
            if mem.original_profile_id is not None:
                orig_prof = profile_by_id.get(mem.original_profile_id)
                if orig_prof is not None and effective_profile_status(orig_prof, now_utc) != "ERASED":
                    orig_name = orig_prof.display_name
            actor_display_names[str(mem.id)] = orig_name

    return PeopleDirectoryOut(
        space_id=space_id,
        people=people_out,
        actor_display_names=actor_display_names,
    )


def create_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    actor_role_name: str,
    payload: MemberProfileCreateInput,
) -> MemberProfile:
    """
    Creates a passive `RESIDENT` or bounded temporary `GUEST` `MemberProfile` (`OD-01`):
    - `RESIDENT` passive profile: `OWNER` only.
    - `GUEST` profile: `OWNER` or `MEMBER`; requires a future `expires_at` timestamp.
    """
    role_upper = (actor_role_name or "").upper()
    kind = payload.profile_kind.upper()
    now_utc = datetime.now(timezone.utc)

    if kind == "RESIDENT":
        if role_upper != "OWNER":
            raise PeoplePermissionError("Only Space OWNER may create permanent RESIDENT profiles")
        if payload.expires_at is not None:
            raise PeopleValidationError("Permanent RESIDENT profiles cannot have an expires_at timestamp")
        eligible = True if payload.eligible_for_rotation is None else bool(payload.eligible_for_rotation)
        expires_at = None
    else:
        # GUEST
        if role_upper not in ("OWNER", "MEMBER"):
            raise PeoplePermissionError("Forbidden: Role cannot create GUEST profiles")
        if payload.expires_at is None:
            raise PeopleValidationError("Temporary GUEST profiles require an expires_at timestamp")
        exp = payload.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now_utc:
            raise PeopleValidationError("expires_at must be in the future")
        expires_at = exp
        eligible = False if payload.eligible_for_rotation is None else bool(payload.eligible_for_rotation)

    profile = MemberProfile(
        id=uuid.uuid4(),
        space_id=space_id,
        membership_id=None,
        display_name=payload.display_name,
        profile_kind=kind,
        household_role=payload.household_role,
        eligible_for_rotation=eligible,
        status="ACTIVE",
        expires_at=expires_at,
    )
    session.add(profile)
    session.flush()

    ev_payload = MemberProfileCreatedPayload(
        profile_id=str(profile.id),
        profile_kind=profile.profile_kind,
        is_linked=False,
        has_expires_at=profile.expires_at is not None,
    ).model_dump()
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEMBER_PROFILE_CREATED",
        payload=ev_payload,
    )
    return profile


def update_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    actor_role_name: str,
    profile_id: uuid.UUID,
    payload: MemberProfileUpdateInput,
) -> MemberProfile:
    profile = _load_profile_for_update(session, space_id, profile_id)
    if profile is None:
        raise PeopleNotFoundError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    is_owner = (actor_role_name or "").upper() == "OWNER"
    is_self = profile.membership_id == actor_id
    if not is_owner and not is_self:
        raise PeoplePermissionError("Only Space OWNER or the linked profile owner may update this profile")

    if profile.status == "ERASED":
        raise PeopleValidationError("Cannot update an ERASED MemberProfile")
    if profile.status == "ARCHIVED":
        raise PeopleValidationError("Cannot update an ARCHIVED MemberProfile; restore it first")

    # Field-level authorization (BUG-003): non-OWNER self-edit is strictly limited to display_name
    if not is_owner:
        restricted_fields = {"expires_at", "household_role", "eligible_for_rotation"} & payload.model_fields_set
        if restricted_fields:
            raise PeoplePermissionError(
                "Forbidden: Only Space OWNER may modify expires_at, household_role, or eligible_for_rotation"
            )

    changed_fields: list[str] = []
    if payload.display_name is not None and payload.display_name != profile.display_name:
        profile.display_name = payload.display_name
        changed_fields.append("display_name")
    if "household_role" in payload.model_fields_set and payload.household_role != profile.household_role:
        profile.household_role = payload.household_role
        changed_fields.append("household_role")
    if payload.eligible_for_rotation is not None and bool(payload.eligible_for_rotation) != bool(profile.eligible_for_rotation):
        profile.eligible_for_rotation = bool(payload.eligible_for_rotation)
        changed_fields.append("eligible_for_rotation")
    if "expires_at" in payload.model_fields_set:
        if profile.profile_kind == "GUEST":
            if payload.expires_at is None:
                raise PeopleValidationError("Temporary GUEST profiles require an expires_at timestamp")
            exp = payload.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp <= datetime.now(timezone.utc):
                raise PeopleValidationError("expires_at must be in the future")
            if profile.expires_at != exp:
                profile.expires_at = exp
                changed_fields.append("expires_at")
            if profile.status == "EXPIRED":
                profile.status = "ACTIVE"
                if "status" not in changed_fields:
                    changed_fields.append("status")
            # Keep authoritative SpaceMembership.access_expires_at in sync on OWNER renewal (DEC-001)
            if profile.membership_id is not None:
                mem_stmt = select(SpaceMembership).where(
                    SpaceMembership.id == profile.membership_id,
                    SpaceMembership.space_id == space_id,
                )
                bind = session.get_bind()
                if bind is not None and bind.dialect.name == "postgresql":
                    mem_stmt = mem_stmt.with_for_update(of=SpaceMembership)
                linked_mem = session.execute(mem_stmt).scalar_one_or_none()
                if linked_mem is not None:
                    linked_mem.access_expires_at = exp
                    linked_mem.updated_at = datetime.now(timezone.utc)
        else:
            if payload.expires_at is not None:
                raise PeopleValidationError("Permanent RESIDENT profiles cannot have an expires_at timestamp")
            if profile.expires_at is not None:
                profile.expires_at = None
                changed_fields.append("expires_at")

    if changed_fields:
        profile.updated_at = datetime.now(timezone.utc)
        session.flush()
        ev_payload = MemberProfileUpdatedPayload(
            profile_id=str(profile.id),
            changed_fields=changed_fields,
        ).model_dump()
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="MEMBER_PROFILE_UPDATED",
            payload=ev_payload,
        )
    return profile


def archive_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> MemberProfile:
    """Reversibly archives a `MemberProfile` and runs synchronous lifecycle cleanup (`PPL-041`, `OD-16`)."""
    profile = _load_profile_for_update(session, space_id, profile_id)
    if profile is None:
        raise PeopleNotFoundError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    if profile.status == "ERASED":
        raise PeopleValidationError("Cannot archive an ERASED MemberProfile")
    if profile.status == "ARCHIVED":
        return profile

    previous_status = profile.status
    now_utc = datetime.now(timezone.utc)
    profile.status = "ARCHIVED"
    profile.archived_at = now_utc
    profile.updated_at = now_utc
    session.flush()

    dispatch_profile_deactivated(session, space_id, profile.id, reason="ARCHIVED")

    ev_payload = MemberProfileArchivedPayload(
        profile_id=str(profile.id),
        previous_status=previous_status,
    ).model_dump()
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEMBER_PROFILE_ARCHIVED",
        payload=ev_payload,
    )
    return profile


def restore_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> MemberProfile:
    """Restores an `ARCHIVED` `MemberProfile` back to `ACTIVE` (`PPL-041`)."""
    profile = _load_profile_for_update(session, space_id, profile_id)
    if profile is None:
        raise PeopleNotFoundError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    if profile.status == "ERASED":
        raise PeopleValidationError("Cannot restore an ERASED MemberProfile")
    if profile.status != "ARCHIVED":
        raise PeopleValidationError(f"MemberProfile '{profile_id}' is not ARCHIVED (status={profile.status})")

    profile.status = "ACTIVE"
    profile.archived_at = None
    profile.updated_at = datetime.now(timezone.utc)
    session.flush()

    ev_payload = MemberProfileUpdatedPayload(
        profile_id=str(profile.id),
        changed_fields=["status"],
    ).model_dump()
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEMBER_PROFILE_UPDATED",
        payload=ev_payload,
    )
    return profile


def link_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    profile_id: uuid.UUID,
    membership_id: uuid.UUID,
) -> MemberProfile:
    """
    Links a passive `MemberProfile` to an active `SpaceMembership` (`PPL-040`, `PPL-045`).
    Enforces bidirectional `OD-18` (`DEC-004`):
    - A `SpaceMembership` may only ever be re-linked to its `original_profile_id`.
    - A `MemberProfile` previously bound as another membership's `original_profile_id` cannot be linked to a different membership.
    """
    _lock_space_row(session, space_id)

    mem_stmt = select(SpaceMembership).where(
        SpaceMembership.id == membership_id,
        SpaceMembership.space_id == space_id,
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        mem_stmt = mem_stmt.with_for_update(of=SpaceMembership)
    membership = session.execute(mem_stmt).scalar_one_or_none()
    if membership is None:
        raise PeopleNotFoundError(f"SpaceMembership '{membership_id}' not found in space '{space_id}'")

    profile = _load_profile_for_update(session, space_id, profile_id)
    if profile is None:
        raise PeopleNotFoundError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    now_utc = datetime.now(timezone.utc)
    if profile.status == "ERASED":
        raise PeopleValidationError("Cannot link an ERASED MemberProfile")
    if profile.status == "ARCHIVED":
        raise PeopleValidationError("Cannot link an ARCHIVED MemberProfile")
    if effective_profile_status(profile, now_utc) == "EXPIRED":
        raise PeopleValidationError("Cannot link an EXPIRED GUEST MemberProfile")
    if membership.status != "ACTIVE":
        raise PeopleValidationError("Cannot link a MemberProfile to a REVOKED SpaceMembership")

    role = session.execute(
        select(Role).where(Role.id == membership.role_id, Role.space_id == space_id)
    ).scalar_one_or_none()
    if role is not None and role.name == "OWNER" and profile.profile_kind == "GUEST":
        raise PeopleValidationError("Cannot link a temporary GUEST MemberProfile to an OWNER SpaceMembership")

    if profile.membership_id is not None and profile.membership_id != membership.id:
        raise PeopleConflictError("MemberProfile is already linked to another SpaceMembership")

    existing_for_mem = session.execute(
        select(MemberProfile).where(
            MemberProfile.space_id == space_id,
            MemberProfile.membership_id == membership.id,
        )
    ).scalar_one_or_none()
    if existing_for_mem is not None and existing_for_mem.id != profile.id:
        raise PeopleConflictError("SpaceMembership is already linked to another MemberProfile")

    # OD-18 (Forward): One-human-per-membership lifetime relinking guard
    if (
        membership.original_profile_id is not None
        and membership.original_profile_id != profile.id
    ):
        raise PeopleConflictError(
            "SpaceMembership cannot be relinked to a different MemberProfile (one-human-per-membership invariant)"
        )

    # OD-18 (Reverse / DEC-004 / BUG-004): Profile previously owned by another membership cannot transfer to a new account
    prior_owner_membership = session.execute(
        select(SpaceMembership).where(
            SpaceMembership.space_id == space_id,
            SpaceMembership.original_profile_id == profile.id,
            SpaceMembership.id != membership.id,
        )
    ).scalar_one_or_none()
    if prior_owner_membership is not None:
        raise PeopleConflictError(
            "MemberProfile was previously bound to another SpaceMembership and cannot be transferred (OD-18)"
        )

    if profile.membership_id == membership.id:
        if membership.original_profile_id is None:
            membership.original_profile_id = profile.id
        if profile.profile_kind == "GUEST" and profile.expires_at is not None:
            membership.access_expires_at = profile.expires_at
        session.flush()
        return profile

    profile.membership_id = membership.id
    profile.updated_at = now_utc
    if membership.original_profile_id is None:
        membership.original_profile_id = profile.id
        membership.updated_at = now_utc
    if profile.profile_kind == "GUEST" and profile.expires_at is not None:
        membership.access_expires_at = profile.expires_at
        membership.updated_at = now_utc
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEMBER_PROFILE_LINKED",
        payload=MemberProfileLinkedPayload(
            profile_id=str(profile.id),
            membership_id=str(membership.id),
        ).model_dump(),
    )
    return profile


def unlink_member_profile(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> MemberProfile:
    """
    Unlinks a `MemberProfile` from its `SpaceMembership`, preserving `membership.original_profile_id`
    (for `OD-18`) and `membership.access_expires_at` (for `DEC-001` / `BUG-001`).
    """
    _lock_space_row(session, space_id)

    profile = _load_profile_for_update(session, space_id, profile_id)
    if profile is None:
        raise PeopleNotFoundError(f"MemberProfile '{profile_id}' not found in space '{space_id}'")

    if profile.membership_id is None:
        raise PeopleValidationError("MemberProfile is not currently linked to a SpaceMembership")

    previous_membership_id = profile.membership_id
    mem_stmt = select(SpaceMembership).where(
        SpaceMembership.id == previous_membership_id,
        SpaceMembership.space_id == space_id,
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        mem_stmt = mem_stmt.with_for_update(of=SpaceMembership)
    membership = session.execute(mem_stmt).scalar_one_or_none()

    now_utc = datetime.now(timezone.utc)
    if membership is not None:
        if membership.original_profile_id is None:
            membership.original_profile_id = profile.id
            membership.updated_at = now_utc
        if profile.profile_kind == "GUEST" and profile.expires_at is not None and membership.access_expires_at is None:
            membership.access_expires_at = profile.expires_at
            membership.updated_at = now_utc

    profile.membership_id = None
    profile.updated_at = now_utc
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEMBER_PROFILE_UNLINKED",
        payload=MemberProfileUnlinkedPayload(
            profile_id=str(profile.id),
            previous_membership_id=str(previous_membership_id),
        ).model_dump(),
    )
    return profile
