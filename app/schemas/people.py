from __future__ import annotations

import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ensure_utc_datetime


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
