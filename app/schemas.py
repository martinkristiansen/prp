from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, AliasChoices, field_validator

from app.models import VALID_ITEM_STATUSES


def ensure_utc_datetime(v: datetime) -> datetime:
    """Attach UTC timezone to naive datetimes loaded from database (which stores UTC)."""
    if isinstance(v, datetime) and v.tzinfo is None:
        return v.replace(tzinfo=timezone.utc)
    return v


# ---------------------------------------------------------------------------
# Validation Helpers
# ---------------------------------------------------------------------------

def clean_container_name(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip()
    if not cleaned:
        raise ValueError("Container name cannot be empty or whitespace only")
    if len(cleaned) > 100:
        raise ValueError("Container name cannot exceed 100 characters")
    return cleaned

def clean_container_code(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip()
    return cleaned if cleaned else None

def clean_container_type(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if not cleaned:
        raise ValueError("Container type cannot be empty")
    if len(cleaned) > 30:
        raise ValueError("Container type cannot exceed 30 characters")
    return cleaned

def clean_item_name(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip()
    if not cleaned:
        raise ValueError("Item name cannot be empty or whitespace only")
    if len(cleaned) > 150:
        raise ValueError("Item name cannot exceed 150 characters")
    return cleaned

def clean_quantity(v: Decimal | None) -> Decimal | None:
    if v is None:
        return None
    if v < 0:
        raise ValueError("Item quantity cannot be negative")
    if not v.is_finite():
        raise ValueError("Item quantity must be a finite number")
    if v >= Decimal("100000000"):
        raise ValueError("Item quantity exceeds maximum supported limit (99,999,999.99)")
    return v.quantize(Decimal("0.01"))

def clean_unit(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip()
    if not cleaned:
        raise ValueError("Unit cannot be empty or whitespace only")
    if len(cleaned) > 20:
        raise ValueError("Unit cannot exceed 20 characters")
    return cleaned

def clean_status(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if not cleaned:
        raise ValueError("Item status cannot be empty")
    if cleaned not in VALID_ITEM_STATUSES:
        raise ValueError(f"Invalid status '{cleaned}'. Allowed statuses are: {sorted(VALID_ITEM_STATUSES)}")
    return cleaned

def clean_tags(v: list[str] | None) -> list[str]:
    if v is None:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for tag in v:
        if not isinstance(tag, str):
            raise ValueError("Tags must be strings")
        t = tag.strip().lower()
        if not t:
            continue
        if len(t) > 50:
            raise ValueError("Tag length cannot exceed 50 characters")
        if t not in seen:
            seen.add(t)
            cleaned.append(t)
    return cleaned

def clean_metadata(v: dict[str, Any] | None) -> dict[str, Any]:
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise ValueError("Item metadata must be a dictionary")
    for k in v.keys():
        if not isinstance(k, str) or not k.strip():
            raise ValueError("Metadata keys must be non-empty strings")
        if len(k) > 100:
            raise ValueError("Metadata key cannot exceed 100 characters")
    try:
        json.dumps(v)
    except (TypeError, OverflowError) as e:
        raise ValueError(f"Item metadata is not JSON serializable: {e}")
    return v


# ---------------------------------------------------------------------------
# Container Schemas (Epic B)
# ---------------------------------------------------------------------------

class ContainerBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Container name")
    code: str | None = Field(default=None, max_length=50, description="Unique QR or slug per space")
    container_type: str = Field(..., max_length=30, description="Container type, e.g. LOCATION, SHELF, BOX")
    description: str | None = Field(default=None, description="Optional description")
    parent_id: uuid.UUID | None = Field(default=None, description="Parent container ID if nested")

    @field_validator("name")
    @classmethod
    def val_name(cls, v: str) -> str:
        res = clean_container_name(v)
        assert res is not None
        return res

    @field_validator("code")
    @classmethod
    def val_code(cls, v: str | None) -> str | None:
        return clean_container_code(v)

    @field_validator("container_type")
    @classmethod
    def val_type(cls, v: str) -> str:
        res = clean_container_type(v)
        assert res is not None
        return res


class ContainerCreate(ContainerBase):
    pass


class ContainerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, max_length=50)
    container_type: str | None = Field(default=None, max_length=30)
    description: str | None = None
    parent_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def val_name(cls, v: str | None) -> str | None:
        return clean_container_name(v)

    @field_validator("code")
    @classmethod
    def val_code(cls, v: str | None) -> str | None:
        return clean_container_code(v)

    @field_validator("container_type")
    @classmethod
    def val_type(cls, v: str | None) -> str | None:
        return clean_container_type(v)


class ContainerOut(ContainerBase):
    id: uuid.UUID
    space_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class ContainerTreeOut(ContainerOut):
    children: list[ContainerTreeOut] = Field(default_factory=list, description="Nested child containers")


class ContainerDetailOut(ContainerOut):
    children: list[ContainerOut] = Field(default_factory=list, description="Direct child containers")
    items: list[ItemOut] = Field(default_factory=list, description="Items stored inside this container")


# ---------------------------------------------------------------------------
# Item Schemas (Epic C)
# ---------------------------------------------------------------------------

class ItemBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=150, description="Item name")
    quantity: Decimal = Field(default=Decimal("1.00"), ge=0, description="Item quantity")
    unit: str = Field(default="pcs", max_length=20, description="Item unit of measurement")
    status: str = Field(default="AVAILABLE", max_length=30, description="Item status, e.g. AVAILABLE, IN_USE")
    tags: list[str] = Field(default_factory=list, description="Search and categorization tags")
    item_metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("item_metadata", "metadata"),
        serialization_alias="item_metadata",
        description="Custom item metadata/attributes"
    )

    @field_validator("name")
    @classmethod
    def val_name(cls, v: str) -> str:
        res = clean_item_name(v)
        assert res is not None
        return res

    @field_validator("quantity")
    @classmethod
    def val_quantity(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("unit")
    @classmethod
    def val_unit(cls, v: str) -> str:
        res = clean_unit(v)
        assert res is not None
        return res

    @field_validator("status")
    @classmethod
    def val_status(cls, v: str) -> str:
        res = clean_status(v)
        assert res is not None
        return res

    @field_validator("tags")
    @classmethod
    def val_tags(cls, v: list[str]) -> list[str]:
        return clean_tags(v)

    @field_validator("item_metadata")
    @classmethod
    def val_metadata(cls, v: dict[str, Any]) -> dict[str, Any]:
        return clean_metadata(v)


class ItemCreate(ItemBase):
    container_id: uuid.UUID | None = Field(
        default=None,
        description="Target container ID (can also be derived from route parameter)"
    )


class ItemUpdate(BaseModel):
    container_id: uuid.UUID | None = Field(
        default=None,
        description="New container ID if moving item"
    )
    name: str | None = Field(default=None, min_length=1, max_length=150)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=20)
    status: str | None = Field(default=None, max_length=30)
    tags: list[str] | None = None
    item_metadata: dict[str, Any] | None = Field(
        default=None,
        validation_alias=AliasChoices("item_metadata", "metadata"),
        serialization_alias="item_metadata"
    )

    @field_validator("name")
    @classmethod
    def val_name(cls, v: str | None) -> str | None:
        return clean_item_name(v)

    @field_validator("quantity")
    @classmethod
    def val_quantity(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("unit")
    @classmethod
    def val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v)

    @field_validator("status")
    @classmethod
    def val_status(cls, v: str | None) -> str | None:
        return clean_status(v)

    @field_validator("tags")
    @classmethod
    def val_tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return clean_tags(v)

    @field_validator("item_metadata")
    @classmethod
    def val_metadata(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is None:
            return None
        return clean_metadata(v)


class ItemOut(ItemBase):
    id: uuid.UUID
    space_id: uuid.UUID
    container_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class ItemSearchOut(ItemOut):
    path: str = Field(..., description="Breadcrumb path of containers, e.g. Garasje > Hylle A > Plastkasse #4")
    container_name: str = Field(..., description="Name of the direct container housing the item")


# ---------------------------------------------------------------------------
# Event Schemas (Audit & Activity Logging)
# ---------------------------------------------------------------------------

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


# Rebuild self-referencing models after all schema definitions
ContainerTreeOut.model_rebuild()
ContainerDetailOut.model_rebuild()
