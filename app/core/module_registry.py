from __future__ import annotations

import functools
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from flask import Blueprint, abort, g, jsonify, make_response, request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import SpaceModule
from app.schemas.identity import SpaceModuleOut
from app.services.event_service import emit_event

CORE_PLATFORM_MODULES: tuple[str, ...] = ("auth", "spaces", "people", "events", "media", "search")


@dataclass(frozen=True)
class ModuleDefinition:
    key: str
    default_enabled: bool = True
    item_domains: tuple[str, ...] = ()


MODULE_DEFINITIONS: tuple[ModuleDefinition, ...] = (
    ModuleDefinition("inventory", default_enabled=True, item_domains=("ASSET", "CONSUMABLE")),
    ModuleDefinition("tasks", default_enabled=True),
    ModuleDefinition("procurement", default_enabled=True),
    ModuleDefinition("food", default_enabled=True, item_domains=("FOOD",)),
    ModuleDefinition("integrations", default_enabled=True),
)

MODULE_REGISTRY: dict[str, ModuleDefinition] = {m.key: m for m in MODULE_DEFINITIONS}
MODULE_ORDER: tuple[str, ...] = tuple(m.key for m in MODULE_DEFINITIONS)


class UnknownModuleError(ValueError):
    """Raised when referencing a module key outside MODULE_REGISTRY (or a non-toggleable core module)."""


class ModuleDisabledError(PermissionError):
    """Raised in service layer when a required Space module is disabled."""

    def __init__(self, space_id: uuid.UUID, module_key: str) -> None:
        self.space_id = space_id
        self.module_key = module_key
        super().__init__(f"Module '{module_key}' is disabled for space '{space_id}'")


def _normalize_module_key(module_key: str) -> str:
    if not isinstance(module_key, str) or not module_key.strip():
        raise UnknownModuleError("module_key must be a non-empty string")
    normalized = module_key.strip().lower()
    if normalized not in MODULE_REGISTRY:
        raise UnknownModuleError(
            f"Unknown or non-configurable module '{module_key}'. "
            f"Configurable modules: {list(MODULE_ORDER)}"
        )
    return normalized


def seed_default_space_modules(session: Session, space_id: uuid.UUID) -> list[SpaceModule]:
    """
    Idempotently ensures every configurable business module has a row for `space_id`.
    Does not emit events so Space initialization preserves its single ownership event contract.
    """
    existing_keys = {
        row[0]
        for row in session.execute(
            select(SpaceModule.module_key).where(SpaceModule.space_id == space_id)
        ).all()
    }

    created: list[SpaceModule] = []
    for defn in MODULE_DEFINITIONS:
        if defn.key not in existing_keys:
            row = SpaceModule(
                id=uuid.uuid4(),
                space_id=space_id,
                module_key=defn.key,
                enabled=defn.default_enabled,
                config_json={},
            )
            session.add(row)
            created.append(row)

    if created:
        session.flush()
    return created


def get_space_module_states(session: Session, space_id: uuid.UUID) -> list[SpaceModuleOut]:
    """
    Returns ordered module configuration states for `space_id`.
    Missing rows fall back safely to `ModuleDefinition.default_enabled` for backward compatibility.
    """
    rows = session.execute(
        select(SpaceModule).where(SpaceModule.space_id == space_id)
    ).scalars().all()
    by_key = {row.module_key: row for row in rows}

    states: list[SpaceModuleOut] = []
    for defn in MODULE_DEFINITIONS:
        row = by_key.get(defn.key)
        if row is not None:
            states.append(
                SpaceModuleOut(
                    module_key=defn.key,
                    enabled=bool(row.enabled),
                    default_enabled=defn.default_enabled,
                    config_json=dict(row.config_json or {}),
                    updated_at=row.updated_at,
                )
            )
        else:
            states.append(
                SpaceModuleOut(
                    module_key=defn.key,
                    enabled=defn.default_enabled,
                    default_enabled=defn.default_enabled,
                    config_json={},
                    updated_at=None,
                )
            )
    return states


def list_enabled_module_keys(session: Session, space_id: uuid.UUID) -> list[str]:
    return [m.module_key for m in get_space_module_states(session, space_id) if m.enabled]


def is_module_enabled(session: Session, space_id: uuid.UUID, module_key: str) -> bool:
    key = _normalize_module_key(module_key)
    defn = MODULE_REGISTRY[key]
    row = session.execute(
        select(SpaceModule).where(
            SpaceModule.space_id == space_id,
            SpaceModule.module_key == key,
        )
    ).scalar_one_or_none()
    if row is None:
        return defn.default_enabled
    return bool(row.enabled)


def get_enabled_item_domains(session: Session, space_id: uuid.UUID) -> set[str]:
    enabled_keys = set(list_enabled_module_keys(session, space_id))
    domains: set[str] = set()
    for defn in MODULE_DEFINITIONS:
        if defn.key in enabled_keys:
            domains.update(defn.item_domains)
    return domains


def module_for_item_domain(domain: str | None) -> str:
    normalized = (domain or "ASSET").strip().upper()
    if normalized == "FOOD":
        return "food"
    return "inventory"


def set_space_module_enabled(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    module_key: str,
    enabled: bool,
    config_json: dict[str, Any] | None = None,
) -> SpaceModuleOut:
    """
    Enables or disables a configurable module for `space_id` and records a pseudonymous audit event.
    """
    key = _normalize_module_key(module_key)
    defn = MODULE_REGISTRY[key]
    now_utc = datetime.now(timezone.utc)

    row = session.execute(
        select(SpaceModule).where(
            SpaceModule.space_id == space_id,
            SpaceModule.module_key == key,
        )
    ).scalar_one_or_none()

    if row is not None:
        previous_enabled = bool(row.enabled)
        row.enabled = bool(enabled)
        row.updated_at = now_utc
        if config_json is not None:
            row.config_json = dict(config_json)
    else:
        previous_enabled = defn.default_enabled
        row = SpaceModule(
            id=uuid.uuid4(),
            space_id=space_id,
            module_key=key,
            enabled=bool(enabled),
            config_json=dict(config_json) if config_json is not None else {},
            updated_at=now_utc,
        )
        session.add(row)

    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="SPACE_MODULE_UPDATED",
        payload={
            "module_key": key,
            "enabled": bool(row.enabled),
            "previous_enabled": previous_enabled,
        },
    )

    return SpaceModuleOut(
        module_key=key,
        enabled=bool(row.enabled),
        default_enabled=defn.default_enabled,
        config_json=dict(row.config_json or {}),
        updated_at=row.updated_at,
    )


def abort_module_disabled(space_id: uuid.UUID, module_key: str) -> None:
    abort(
        make_response(
            jsonify(
                {
                    "error": f"Module '{module_key}' is disabled for this space",
                    "code": "MODULE_DISABLED",
                    "module_key": module_key,
                    "space_id": str(space_id),
                }
            ),
            403,
        )
    )


def _ensure_space_member_verified(session: Session, space_id: uuid.UUID) -> None:
    """
    Guarantees Space existence and membership are verified (401/404) before revealing
    whether any module is enabled or disabled in that Space.
    """
    curr_user = getattr(g, "current_user", None)
    if curr_user is None or curr_user.space_id != space_id:
        from app.core.authorization import authorize_space_access

        authorize_space_access(session, space_id, required_capability="space:read")


def require_module_enabled(
    space_id: uuid.UUID,
    module_key: str,
    session: Session | None = None,
) -> None:
    if session is None:
        from app.database import get_db_session

        session = get_db_session()

    _ensure_space_member_verified(session, space_id)
    if not is_module_enabled(session, space_id, module_key):
        abort_module_disabled(space_id, _normalize_module_key(module_key))


def require_any_module_enabled(
    space_id: uuid.UUID,
    module_keys: Iterable[str],
    primary_module: str,
    session: Session | None = None,
) -> None:
    if session is None:
        from app.database import get_db_session

        session = get_db_session()

    _ensure_space_member_verified(session, space_id)
    keys = [_normalize_module_key(k) for k in module_keys]
    if not any(is_module_enabled(session, space_id, k) for k in keys):
        abort_module_disabled(space_id, _normalize_module_key(primary_module))


def module_required(module_key: str) -> Callable:
    """Route decorator enforcing that `module_key` is enabled for the route's `space_id`."""
    normalized_key = _normalize_module_key(module_key)

    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            space_id = kwargs.get("space_id")
            if space_id is None and request.view_args:
                space_id = request.view_args.get("space_id")
            if isinstance(space_id, str):
                space_id = uuid.UUID(space_id)
            if isinstance(space_id, uuid.UUID):
                require_module_enabled(space_id, normalized_key)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def register_blueprint_module_guard(bp: Blueprint, module_key: str) -> None:
    """Registers a blueprint-level before_request hook checking `module_key` for `space_id` routes."""
    normalized_key = _normalize_module_key(module_key)

    @bp.before_request
    def _enforce_blueprint_module():
        view_args = request.view_args or {}
        space_id = view_args.get("space_id")
        if isinstance(space_id, str):
            try:
                space_id = uuid.UUID(space_id)
            except ValueError:
                return None
        if isinstance(space_id, uuid.UUID):
            require_module_enabled(space_id, normalized_key)
        return None
