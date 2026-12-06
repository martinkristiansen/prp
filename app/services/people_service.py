from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import MemberProfile, Role, SpaceMembership, User
from app.schemas.people import MemberProfileDirectoryOut, PeopleDirectoryOut
from app.services.identity_service import derive_default_display_name


def _effective_profile_status(profile: MemberProfile, now_utc: datetime) -> str:
    """
    Enforces lazy validation-time guest expiration (`OD-21`) without requiring background cron jobs.
    """
    if (
        profile.profile_kind == "GUEST"
        and profile.status == "ACTIVE"
        and profile.expires_at is not None
    ):
        exp = profile.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now_utc:
            return "EXPIRED"
    return profile.status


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
        eff_status = _effective_profile_status(prof, now_utc)
        mem = membership_by_id.get(prof.membership_id) if prof.membership_id is not None else None
        is_linked = mem is not None and mem.status == "ACTIVE"
        role_name = role_name_by_id.get(mem.role_id) if mem is not None else None

        if prof.membership_id is not None:
            covered_membership_ids.add(prof.membership_id)
            # ERASED profiles resolve to None so UI displays localized "Former member"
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

    # Ensure unlinked/revoked memberships without a profile still map to None ("Former member")
    for mem in memberships:
        if mem.id not in covered_membership_ids:
            actor_display_names[str(mem.id)] = None

    # Read-only fallback for legacy test fixtures that inserted `users` directly without `member_profiles`
    legacy_users = session.execute(
        select(User).where(User.space_id == space_id).order_by(User.id.asc())
    ).scalars().all()
    for u in legacy_users:
        if u.id in covered_membership_ids or u.id in membership_by_id:
            continue
        role_name = role_name_by_id.get(u.role_id)
        fallback_label = "Owner" if role_name == "OWNER" else ("Viewer" if role_name == "VIEWER" else "Member")
        derived_name = derive_default_display_name(u.email, fallback=fallback_label)
        actor_display_names[str(u.id)] = derived_name
        people_out.append(
            MemberProfileDirectoryOut(
                id=u.id,
                space_id=u.space_id,
                membership_id=u.id,
                display_name=derived_name,
                profile_kind="RESIDENT",
                household_role=None,
                eligible_for_rotation=(role_name != "VIEWER"),
                status="ACTIVE",
                is_linked=True,
                expires_at=None,
                role_name=role_name,
            )
        )

    return PeopleDirectoryOut(
        space_id=space_id,
        people=people_out,
        actor_display_names=actor_display_names,
    )
