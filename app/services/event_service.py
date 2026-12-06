import uuid
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.events import Event
from app.models.identity import SpaceMembership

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

# Person-PII and external identity keys that must never be persisted in cleartext inside append-only Event payloads.
# Matched by exact key or `_<pattern>` suffix so domain fields (e.g. `name`, `space_name`,
# `store_name`, food lot `allergens`) remain intact while emails, names, and external subject IDs are redacted.
PII_KEY_PATTERNS = {
    "email",
    "user_email",
    "actor_email",
    "actor_name",
    "user_name",
    "username",
    "full_name",
    "display_name",
    "first_name",
    "last_name",
    "phone",
    "phone_number",
    "mobile",
    "street_address",
    "home_address",
    "birth_date",
    "date_of_birth",
    "national_id",
    "ssn",
    "personal_allergies",
    "dietary_restrictions",
    "medical_notes",
    "allergy_notes",
    "personal_notes",
    "completion_notes",
    "patient",
    "owner_name",
    "subject_id",
    "owner_subject",
    "actor_subject",
    "user_subject",
}


def is_redacted_payload_key(key: str) -> bool:
    """Returns True if `key` represents a credential/secret or cleartext person-PII field."""
    k_str = str(key).strip().lower()
    if any(pattern in k_str for pattern in SENSITIVE_KEY_PATTERNS):
        return True
    if k_str in PII_KEY_PATTERNS:
        return True
    return any(k_str.endswith(f"_{pattern}") for pattern in PII_KEY_PATTERNS)


def sanitize_payload(data: Any) -> Any:
    """
    Recursively redacts sensitive credentials and cleartext person-PII keys from event payloads.
    Guarantees that tokens, secrets, and personal contact/profile fields are never persisted
    or exposed in append-only event logs (ADR-0003).
    """
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for k, v in data.items():
            if is_redacted_payload_key(k):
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
        select(SpaceMembership.id).where(
            SpaceMembership.id == actor_id,
            SpaceMembership.space_id == space_id,
        )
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

