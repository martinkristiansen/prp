from __future__ import annotations

import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ensure_utc_datetime

VALID_MEMBERSHIP_ROLES = {"OWNER", "MEMBER", "VIEWER"}
VALID_REVOKE_PROFILE_OUTCOMES = {"ARCHIVED", "KEEP_PASSIVE"}


class SpaceMembershipGrantInput(BaseModel):
    """OWNER-only input for granting Space access to a verified external subject (`PPL-022`)."""

    model_config = ConfigDict(extra="forbid")

    subject_id: str = Field(..., min_length=1, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    role_name: str = Field(default="MEMBER", max_length=50)
    link_profile_id: uuid.UUID | None = None
    display_name: str | None = Field(default=None, max_length=100)

    @field_validator("subject_id")
    @classmethod
    def _val_subject_id(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("subject_id cannot be empty")
        return cleaned

    @field_validator("email")
    @classmethod
    def _val_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("role_name")
    @classmethod
    def _val_role_name(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_MEMBERSHIP_ROLES:
            raise ValueError(f"role_name must be one of {sorted(VALID_MEMBERSHIP_ROLES)}")
        return cleaned

    @field_validator("display_name")
    @classmethod
    def _val_display_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class SpaceMembershipRoleUpdateInput(BaseModel):
    """OWNER-only input for changing an active membership's Space RBAC role (`PPL-022`, `PPL-044`)."""

    model_config = ConfigDict(extra="forbid")

    role_name: str = Field(..., max_length=50)

    @field_validator("role_name")
    @classmethod
    def _val_role_name(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_MEMBERSHIP_ROLES:
            raise ValueError(f"role_name must be one of {sorted(VALID_MEMBERSHIP_ROLES)}")
        return cleaned


class SpaceMembershipRevokeInput(BaseModel):
    """OWNER-only input for revoking Space access with explicit profile outcome (`OD-04`, `PPL-044`)."""

    model_config = ConfigDict(extra="forbid")

    profile_outcome: str = Field(default="ARCHIVED", max_length=20)

    @field_validator("profile_outcome")
    @classmethod
    def _val_profile_outcome(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_REVOKE_PROFILE_OUTCOMES:
            raise ValueError(
                f"profile_outcome must be one of {sorted(VALID_REVOKE_PROFILE_OUTCOMES)}"
            )
        return cleaned


class MemberProfileLinkInput(BaseModel):
    """OWNER-only input for linking a passive MemberProfile to an active SpaceMembership (`PPL-040`, `PPL-045`)."""

    model_config = ConfigDict(extra="forbid")

    membership_id: uuid.UUID


class SpaceMembershipOut(BaseModel):
    """
    OWNER-only membership management DTO (`OD-08`).
    Exposes account subject_id/email strictly on OWNER-scoped membership endpoints.
    """

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    space_id: uuid.UUID
    user_account_id: uuid.UUID | None = None
    role_name: str
    status: str
    subject_id: str | None = None
    email: str | None = None
    account_status: str | None = None
    linked_profile_id: uuid.UUID | None = None
    linked_profile_display_name: str | None = None
    linked_profile_status: str | None = None
    original_profile_id: uuid.UUID | None = None
    created_at: datetime | None = None
    revoked_at: datetime | None = None

    @field_validator("created_at", "revoked_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class SpaceMembershipsListOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    space_id: uuid.UUID
    memberships: list[SpaceMembershipOut] = Field(default_factory=list)
