from __future__ import annotations

import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ensure_utc_datetime


class MemberProfileCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(..., min_length=1, max_length=100)
    profile_kind: str = Field(default="RESIDENT", max_length=20)
    household_role: str | None = Field(default=None, max_length=30)
    eligible_for_rotation: bool | None = None
    expires_at: datetime | None = None

    @field_validator("display_name")
    @classmethod
    def _val_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("display_name cannot be empty")
        return cleaned

    @field_validator("profile_kind")
    @classmethod
    def _val_kind(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in ("RESIDENT", "GUEST"):
            raise ValueError("profile_kind must be 'RESIDENT' or 'GUEST'")
        return cleaned

    @field_validator("household_role")
    @classmethod
    def _val_household_role(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("expires_at", mode="after")
    @classmethod
    def _val_exp_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class MemberProfileUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    household_role: str | None = Field(default=None, max_length=30)
    eligible_for_rotation: bool | None = None
    expires_at: datetime | None = None

    @field_validator("display_name")
    @classmethod
    def _val_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("display_name cannot be empty")
        return cleaned

    @field_validator("household_role")
    @classmethod
    def _val_household_role(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("expires_at", mode="after")
    @classmethod
    def _val_update_exp_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class MemberProfileDirectoryOut(BaseModel):
    """
    Space-local People directory entry (`PPL-021`, `OD-08`).
    Strictly excludes `email` and `subject_id` across all roles on the general directory endpoint.
    """

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    space_id: uuid.UUID
    membership_id: uuid.UUID | None = None
    display_name: str | None = None
    profile_kind: str = "RESIDENT"
    household_role: str | None = None
    eligible_for_rotation: bool = True
    status: str = "ACTIVE"
    is_linked: bool = False
    expires_at: datetime | None = None
    role_name: str | None = None

    @field_validator("expires_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class PeopleDirectoryOut(BaseModel):
    """
    Core platform People directory response (`GET /api/spaces/<space_id>/people`).
    Includes `actor_display_names` keyed by `membership_id` (legacy `actor_id`) -> `display_name | None`
    so `ActivityFeed` resolves historical actors cleanly without coupling to `tasks` (`PPL-050`, `PPL-051`).
    """

    model_config = ConfigDict(extra="forbid")

    space_id: uuid.UUID
    people: list[MemberProfileDirectoryOut] = Field(default_factory=list)
    actor_display_names: dict[str, str | None] = Field(default_factory=dict)
