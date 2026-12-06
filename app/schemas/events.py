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


# ==============================================================================
# People & Membership Event Allowlist Payloads (PPL-023, ADR-0004 D5)
# Strictly pseudonymous internal UUIDs & enums only — zero display_name, email,
# subject_id, or user-authored free-text permitted.
# ==============================================================================


class MemberProfileCreatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    profile_kind: str
    is_linked: bool
    has_expires_at: bool = False


class MemberProfileUpdatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    changed_fields: list[str]


class MemberProfileArchivedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    previous_status: str


class MemberProfileErasedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    previous_status: str


class SpaceMembershipGrantedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    membership_id: str
    role_name: str
    linked_profile_id: str | None = None


class SpaceMembershipRoleChangedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    membership_id: str
    previous_role_name: str
    new_role_name: str


class SpaceMembershipRevokedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    membership_id: str
    profile_outcome: str


class MemberProfileLinkedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    membership_id: str


class MemberProfileUnlinkedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    previous_membership_id: str


class UserAccountStatusChangedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_account_id: str
    previous_status: str
    new_status: str
