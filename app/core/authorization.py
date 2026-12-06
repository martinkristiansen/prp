from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Callable, TypeVar

from flask import abort, g, jsonify, make_response
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_actor
from app.models.identity import MemberProfile, Role, Space, SpaceMembership, UserAccount

T = TypeVar("T")

# Centralized role-to-capability mappings
ROLE_CAPABILITIES: dict[str, set[str]] = {
    "OWNER": {"space:read", "space:write", "space:import", "space:admin"},
    "MEMBER": {"space:read", "space:write"},
    "VIEWER": {"space:read"},
}


def is_membership_expired(
    membership: SpaceMembership,
    profile: MemberProfile | None = None,
    now_utc: datetime | None = None,
) -> bool:
    """
    Authoritative expiration check (`DEC-001`, `BUG-001`):
    1. Checks `SpaceMembership.access_expires_at` directly so archiving, erasing, or unlinking
       a `MemberProfile` can NEVER bypass temporary guest expiration.
    2. Also checks linked `GUEST` `MemberProfile` expiration (`OD-21`) as defense in depth.
    """
    now = now_utc or datetime.now(timezone.utc)
    if membership.access_expires_at is not None:
        exp = membership.access_expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now:
            return True

    if profile is not None:
        from app.services.people_service import effective_profile_status

        if effective_profile_status(profile, now) == "EXPIRED":
            return True

    return False


def is_membership_guest(
    membership: SpaceMembership,
    profile: MemberProfile | None = None,
) -> bool:
    """Returns True if the membership represents time-bounded temporary GUEST access."""
    if membership.access_expires_at is not None:
        return True
    if profile is not None and profile.profile_kind == "GUEST":
        return True
    return False


def count_effective_active_owners(
    session: Session,
    space_id: uuid.UUID,
    now_utc: datetime | None = None,
) -> int:
    """
    Counts `SpaceMembership` rows that can actually administer `space_id` (`BUG-006`, `DISC-001`):
    - `SpaceMembership.status == 'ACTIVE'` and `Role.name == 'OWNER'` (scoped to `space_id`)
    - `UserAccount` exists, `status == 'ACTIVE'`, and non-empty `subject_id`
    - Not expired and not a temporary `GUEST`
    - Linked `MemberProfile` (if present) is not `ARCHIVED` or `ERASED`
    """
    owner_role = session.execute(
        select(Role).where(Role.space_id == space_id, Role.name == "OWNER")
    ).scalar_one_or_none()
    if owner_role is None:
        return 0

    owner_memberships = session.execute(
        select(SpaceMembership).where(
            SpaceMembership.space_id == space_id,
            SpaceMembership.role_id == owner_role.id,
            SpaceMembership.status == "ACTIVE",
        )
    ).scalars().all()
    if not owner_memberships:
        return 0

    now = now_utc or datetime.now(timezone.utc)
    mem_ids = [m.id for m in owner_memberships]
    profiles_by_mem_id = {
        p.membership_id: p
        for p in session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == space_id,
                MemberProfile.membership_id.in_(mem_ids),
            )
        ).scalars().all()
        if p.membership_id is not None
    }

    acct_ids = [m.user_account_id for m in owner_memberships if m.user_account_id is not None]
    accounts_by_id = (
        {
            a.id: a
            for a in session.execute(
                select(UserAccount).where(UserAccount.id.in_(acct_ids))
            ).scalars().all()
        }
        if acct_ids
        else {}
    )

    effective_count = 0
    for mem in owner_memberships:
        acct = accounts_by_id.get(mem.user_account_id) if mem.user_account_id is not None else None
        if acct is None or acct.status != "ACTIVE" or not (acct.subject_id or "").strip():
            continue
        prof = profiles_by_mem_id.get(mem.id)
        if is_membership_expired(mem, prof, now) or is_membership_guest(mem, prof):
            continue
        if prof is not None and prof.status in ("ARCHIVED", "ERASED"):
            continue
        effective_count += 1

    return effective_count


def authorize_space_access(
    session: Session,
    space_id: uuid.UUID,
    required_capability: str = "space:read",
    required_module: str | None = None,
) -> tuple[SpaceMembership, Role]:
    """
    Enforces Space existence, active Space membership, capability permissions, and optional module activation.
    - Returns (SpaceMembership, Role) on success.
    - Returns 404 Not Found if Space does not exist OR if actor is not an active member of Space
      (strictly prevents leaking Space existence to unauthorized actors).
    - Returns 403 Forbidden if actor lacks required capability, is an expired GUEST, or if `required_module` is disabled.
    """
    # 1. Authenticate actor FIRST so unauthenticated requests cannot enumerate Space UUIDs (401)
    membership = get_current_actor(session, space_id)

    # 2. Validate Space existence and active Space membership without leaking other spaces (404)
    space = session.execute(
        select(Space).where(Space.id == space_id)
    ).scalar_one_or_none()
    if not space or membership.space_id != space_id or membership.status != "ACTIVE":
        abort(make_response(jsonify({"error": "Space not found"}), 404))

    if membership.user_account_id is not None:
        account = session.execute(
            select(UserAccount).where(UserAccount.id == membership.user_account_id)
        ).scalar_one_or_none()
        if account is not None and account.status == "SUSPENDED":
            abort(make_response(jsonify({"error": "Forbidden: Account is suspended"}), 403))
        if account is not None and account.status != "ACTIVE":
            abort(make_response(jsonify({"error": "Unauthorized: Account is not active"}), 401))
        g.current_account = account

    # 3. Enforce role capability permissions strictly scoped to space_id
    role = session.execute(
        select(Role).where(Role.id == membership.role_id, Role.space_id == space_id)
    ).scalar_one_or_none()

    if not role:
        abort(make_response(jsonify({"error": "Forbidden: User has no assigned role in this space"}), 403))

    capabilities = ROLE_CAPABILITIES.get(role.name, set())
    if required_capability not in capabilities:
        abort(
            make_response(
                jsonify(
                    {
                        "error": (
                            f"Forbidden: Role '{role.name}' does not have capability '{required_capability}'"
                        )
                    }
                ),
                403,
            )
        )

    # Resolve linked MemberProfile (if present) and cache in request context
    profile = session.execute(
        select(MemberProfile).where(
            MemberProfile.space_id == space_id,
            MemberProfile.membership_id == membership.id,
        )
    ).scalar_one_or_none()

    # Enforce authoritative membership & lazy guest expiration (DEC-001, BUG-001, OD-21)
    if is_membership_expired(membership, profile):
        abort(make_response(jsonify({"error": "Forbidden: Temporary guest access has expired"}), 403))

    g.current_user = membership
    g.current_role = role
    g.current_membership = membership
    g.current_profile = profile

    # 4. Enforce module availability after authentication, membership, and capability checks
    if required_module is not None:
        from app.core.module_registry import require_module_enabled

        require_module_enabled(space_id, required_module, session=session)

    return membership, role


def space_scoped_select(model_cls: type[T], space_id: uuid.UUID) -> Select[tuple[T]]:
    """Builds a SQLAlchemy select() strictly scoped to `space_id`."""
    if not hasattr(model_cls, "space_id"):
        raise TypeError(f"Model {model_cls.__name__} is not space-scoped")
    return select(model_cls).where(getattr(model_cls, "space_id") == space_id)


def get_space_entity(
    session: Session,
    model_cls: type[T],
    space_id: uuid.UUID,
    entity_id: uuid.UUID,
) -> T | None:
    """Fetches a single entity by primary key `id` strictly scoped to `space_id`."""
    if not hasattr(model_cls, "space_id") or not hasattr(model_cls, "id"):
        raise TypeError(f"Model {model_cls.__name__} must define 'id' and 'space_id'")
    return session.execute(
        select(model_cls).where(
            getattr(model_cls, "id") == entity_id,
            getattr(model_cls, "space_id") == space_id,
        )
    ).scalar_one_or_none()


def require_space_entity(
    session: Session,
    model_cls: type[T],
    space_id: uuid.UUID,
    entity_id: uuid.UUID,
    error_factory: Callable[[str], Exception] | None = None,
    label: str | None = None,
) -> T:
    """Returns a Space-scoped entity or raises `error_factory(message)` (default LookupError)."""
    entity = get_space_entity(session, model_cls, space_id, entity_id)
    if entity is None:
        msg = f"{label or model_cls.__name__} not found in this space"
        raise (error_factory(msg) if error_factory is not None else LookupError(msg))
    return entity
