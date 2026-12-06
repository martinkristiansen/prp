from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.schemas.common import ensure_utc_datetime


class CreateSpaceSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    @field_validator("name")
    @classmethod
    def _val_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Space name cannot be empty")
        if len(cleaned) > 100:
            raise ValueError("Space name cannot exceed 100 characters")
        return cleaned


class SpaceModuleOut(BaseModel):
    module_key: str
    enabled: bool
    default_enabled: bool = True
    config_json: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime | None = None

    @field_validator("updated_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class SpaceModulesListOut(BaseModel):
    space_id: uuid.UUID
    enabled_modules: list[str] = Field(default_factory=list)
    modules: list[SpaceModuleOut] = Field(default_factory=list)


class SpaceModuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    config_json: dict[str, Any] | None = None

    @field_validator("config_json")
    @classmethod
    def _val_config_json(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is None:
            return None
        if not isinstance(v, dict):
            raise ValueError("config_json must be a JSON object")
        for k in v.keys():
            if not isinstance(k, str) or not k.strip():
                raise ValueError("config_json keys must be non-empty strings")
            if len(k) > 100:
                raise ValueError("config_json key cannot exceed 100 characters")
        try:
            json.dumps(v)
        except (TypeError, OverflowError) as exc:
            raise ValueError(f"config_json is not JSON serializable: {exc}") from exc
        return v


class AccountDeleteInput(BaseModel):
    """Strict payload schema for DELETE /api/auth/account (BUG-013)."""
    model_config = ConfigDict(extra="forbid")

    erase_linked_profiles: StrictBool = True
