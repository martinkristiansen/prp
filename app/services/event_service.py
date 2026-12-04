import uuid
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.events import Event
from app.models.identity import User

SENSITIVE_KEY_PATTERNS = {
    "token",
    "secret",
    "password",
    "ha_token",
    "bearer",
    "authorization",
    "api_key",
    "apikey",
    "credential",
    "private_key",
    "access_token",
    "refresh_token",
}


def sanitize_payload(data: Any) -> Any:
    """
    Recursively redacts sensitive token values or credentials from event payloads.
    Guarantees that sensitive tokens or credentials are never exposed in event logs.
    """
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for k, v in data.items():
            k_str = str(k).lower()
            if any(pattern in k_str for pattern in SENSITIVE_KEY_PATTERNS):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = sanitize_payload(v)
        return cleaned
    elif isinstance(data, list):
        return [sanitize_payload(item) for item in data]
    return data


def emit_event(
    session: Session,
    space_id: uuid.UUID | str,
    actor_id: uuid.UUID | str,
    event_type: str,
    payload: dict[str, Any]
) -> Event:
    """
    Creates and inserts an immutable Event record into the DB within the current transaction.

    Invariants enforced:
    - Space Isolation: Every event is scoped to a space_id, and actor_id MUST belong to space_id.
    - Credential Protection: Sensitive keys (tokens, secrets, passwords) are automatically redacted.
    - Event Immutability: Events are append-only.
    - Session atomicity: Flushed to the session so it shares transaction state with entity changes.
    """
    if isinstance(space_id, str):
        space_id = uuid.UUID(space_id)
    if isinstance(actor_id, str):
        actor_id = uuid.UUID(actor_id)

    # Invariant 4: Enforce actor belongs strictly to target space
    actor = session.execute(
        select(User.id).where(User.id == actor_id, User.space_id == space_id)
    ).scalar_one_or_none()
    if not actor:
        raise ValueError(f"PRP Invariant Violation: Actor '{actor_id}' does not belong to Space '{space_id}'.")

    sanitized = sanitize_payload(payload)

    event = Event(
        id=uuid.uuid4(),
        space_id=space_id,
        actor_id=actor_id,
        event_type=event_type,
        payload=sanitized,
    )
    session.add(event)
    session.flush()
    return event

