from __future__ import annotations

import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.common import ensure_utc_datetime


class MediaAttachmentOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    item_id: uuid.UUID | None = None
    container_id: uuid.UUID | None = None
    recipe_id: uuid.UUID | None = None
    media_kind: str = "IMAGE"
    original_filename: str | None = None
    mime_type: str = "image/webp"
    byte_size: int = 0
    width: int | None = None
    height: int | None = None
    is_primary: bool = True
    content_url: str
    thumbnail_url: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)
