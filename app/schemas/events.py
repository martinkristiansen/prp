from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ensure_utc_datetime


class EventOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    actor_id: uuid.UUID
    event_type: str
    timestamp: datetime
    payload: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("timestamp", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class PaginatedEventsOut(BaseModel):
    events: list[EventOut] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


class SpaceOwnershipInitializedPayload(BaseModel):
    """Strict allowlist payload for SPACE_OWNERSHIP_INITIALIZED (no email or external subject_id)."""

    model_config = ConfigDict(extra="forbid")

    space_id: str | None = None
    space_name: str
    owner_user_id: str
    initial_bootstrap: bool | None = None
    created_via: str | None = None


class SpaceOwnershipTransferredPayload(BaseModel):
    """Strict allowlist payload for SPACE_OWNERSHIP_TRANSFERRED (pseudonymous internal UUIDs only)."""

    model_config = ConfigDict(extra="forbid")

    space_id: str
    previous_owner_id: str
    new_owner_id: str
    has_reason: bool


class UserSubjectMigratedPayload(BaseModel):
    """Strict allowlist payload for USER_SUBJECT_MIGRATED (no cleartext email or external subject_id)."""

    model_config = ConfigDict(extra="forbid")

    user_id: str
    had_previous_subject: bool
    migration_type: str
