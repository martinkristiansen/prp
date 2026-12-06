from __future__ import annotations

import uuid
from typing import Protocol
from sqlalchemy.orm import Session


class ProfileLifecycleHook(Protocol):
    """
    Minimal synchronous in-process lifecycle hook contract (`PPL-024`, `OD-16`).
    Domain modules (e.g., `tasks`, future `food`) register hooks that execute inside the
    exact same SQLAlchemy transaction as profile archive/erasure — even if the owning
    optional module is currently disabled for that Space (`OD-22`).
    """

    def on_profile_deactivated(
        self,
        session: Session,
        space_id: uuid.UUID,
        profile_id: uuid.UUID,
        reason: str,
    ) -> None: ...

    def on_profile_erased(
        self,
        session: Session,
        space_id: uuid.UUID,
        profile_id: uuid.UUID,
    ) -> None: ...


_REGISTERED_HOOKS: list[ProfileLifecycleHook] = []


def register_profile_lifecycle_hook(hook: ProfileLifecycleHook) -> None:
    """Idempotently registers a synchronous ProfileLifecycleHook by class type."""
    hook_cls = type(hook)
    if any(type(existing) is hook_cls for existing in _REGISTERED_HOOKS):
        return
    _REGISTERED_HOOKS.append(hook)


def dispatch_profile_deactivated(
    session: Session,
    space_id: uuid.UUID,
    profile_id: uuid.UUID,
    reason: str = "ARCHIVED",
) -> None:
    for hook in list(_REGISTERED_HOOKS):
        hook.on_profile_deactivated(session, space_id, profile_id, reason)


def dispatch_profile_erased(
    session: Session,
    space_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> None:
    for hook in list(_REGISTERED_HOOKS):
        hook.on_profile_erased(session, space_id, profile_id)
