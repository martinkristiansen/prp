from __future__ import annotations

import uuid
from typing import Callable, TypeVar

from flask import abort, g, jsonify, make_response
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_actor
from app.models.identity import MemberProfile, Role, Space, SpaceMembership, User, UserAccount

T = TypeVar("T")

# Centralized role-to-capability mappings
ROLE_CAPABILITIES: dict[str, set[str]] = {
    "OWNER": {"space:read", "space:write", "space:import", "space:admin"},
    "MEMBER": {"space:read", "space:write"},
    "VIEWER": {"space:read"},
}


def authorize_space_access(
    session: Session,
    space_id: uuid.UUID,
    required_capability: str = "space:read",
    required_module: str | None = None,
) -> tuple[User, Role]:
    """
    Enforces Space existence, active Space membership, capability permissions, and optional module activation.
    - Returns (User, Role) on success.
    - Returns 404 Not Found if Space does not exist OR if user is not a member of Space
      (strictly prevents leaking Space existence to unauthorized actors).
    - Returns 403 Forbidden if user lacks required capability or if `required_module` is disabled.
    """
    # 1. Authenticate actor FIRST so unauthenticated requests cannot enumerate Space UUIDs (401)
    user = get_current_actor(session, space_id)

    # 2. Validate Space existence and active Space membership without leaking other spaces (404)
    space = session.execute(
        select(Space).where(Space.id == space_id)
    ).scalar_one_or_none()
    if not space or user.space_id != space_id:
        abort(make_response(jsonify({"error": "Space not found"}), 404))

    # Enforce SpaceMembership status if a membership record exists (REVOKED -> 404)
    membership = session.execute(
        select(SpaceMembership).where(
            SpaceMembership.id == user.id,
            SpaceMembership.space_id == space_id,
        )
    ).scalar_one_or_none()
    if membership is not None:
        if membership.status != "ACTIVE":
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
    #    (never trust eager user.role without verifying role.space_id == space_id)
    effective_role_id = membership.role_id if membership is not None else user.role_id
    role = session.execute(
        select(Role).where(Role.id == effective_role_id, Role.space_id == space_id)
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
    profile = None
    if membership is not None:
        profile = session.execute(
            select(MemberProfile).where(
                MemberProfile.space_id == space_id,
                MemberProfile.membership_id == membership.id,
            )
        ).scalar_one_or_none()

    # Enforce lazy validation-time guest expiration (OD-21)
    if profile is not None:
        from app.services.people_service import effective_profile_status

        if effective_profile_status(profile) == "EXPIRED":
            abort(make_response(jsonify({"error": "Forbidden: Temporary guest access has expired"}), 403))

    g.current_user = user
    g.current_role = role
    g.current_membership = membership
    g.current_profile = profile

    # 4. Enforce module availability after authentication, membership, and capability checks
    if required_module is not None:
        from app.core.module_registry import require_module_enabled

        require_module_enabled(space_id, required_module, session=session)

    return user, role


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
