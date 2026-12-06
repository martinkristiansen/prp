from __future__ import annotations

import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ensure_utc_datetime


class MediaAttachmentOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    item_id: uuid.UUID | None = None
    container_id: uuid.UUID | None = None
    recipe_id: uuid.UUID | None = None
    task_definition_id: uuid.UUID | None = None
    media_kind: str = "IMAGE"
    image_origin: str = "ACTUAL_PHOTO"
    original_filename: str | None = None
    mime_type: str = "image/webp"
    byte_size: int = 0
    width: int | None = None
    height: int | None = None
    is_primary: bool = True
    content_url: str
    thumbnail_url: str | None = None
    source_provider: str | None = None
    source_url: str | None = None
    source_author: str | None = None
    source_license: str | None = None
    source_license_url: str | None = None
    source_attribution: str | None = None
    points_awarded: int = 0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class ImageSearchConfigOut(BaseModel):
    enabled: bool = False
    provider: str | None = None
    missing_credentials: bool = False


class ImageSearchCandidateOut(BaseModel):
    selection_token: str
    provider: str
    title: str | None = None
    preview_url: str
    width: int | None = None
    height: int | None = None
    source_url: str | None = None
    author: str | None = None
    license: str | None = None
    license_url: str | None = None
    attribution: str | None = None


class ImageSearchResponseOut(BaseModel):
    provider: str
    query: str
    page: int = 1
    results: list[ImageSearchCandidateOut] = Field(default_factory=list)


class ImportRemoteImageRequest(BaseModel):
    selection_token: str = Field(..., min_length=16, max_length=4096)
    item_id: uuid.UUID | None = None
    container_id: uuid.UUID | None = None
    recipe_id: uuid.UUID | None = None
    task_definition_id: uuid.UUID | None = None
    make_primary: bool | None = None
