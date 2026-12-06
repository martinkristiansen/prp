from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from app.models.inventory import VALID_ITEM_STATUSES, VALID_TEMPLATE_DOMAINS
from app.schemas.common import (
    clean_item_domain,
    clean_metadata,
    clean_precision_level,
    clean_quantity,
    clean_tags,
    clean_unit,
    ensure_utc_datetime,
)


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


def clean_status(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if not cleaned:
        raise ValueError("Item status cannot be empty")
    if cleaned not in VALID_ITEM_STATUSES:
        raise ValueError(f"Invalid status '{cleaned}'. Allowed statuses are: {sorted(VALID_ITEM_STATUSES)}")
    return cleaned


def clean_template_domain(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_TEMPLATE_DOMAINS:
        raise ValueError(f"Invalid domain '{cleaned}'. Allowed: {sorted(VALID_TEMPLATE_DOMAINS)}")
    return cleaned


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
    primary_media_id: uuid.UUID | None = None
    thumbnail_url: str | None = None
    image_url: str | None = None
    primary_media_origin: str | None = None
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


class ItemBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=150, description="Item name")
    domain: str = Field(default="ASSET", max_length=20, description="Item domain: ASSET, CONSUMABLE, FOOD")
    template_id: uuid.UUID | None = Field(default=None, description="Optional reusable template/ingredient link")
    precision_level: str = Field(
        default="CONFIRMED",
        max_length=20,
        description="Inventory precision level: CONFIRMED, ESTIMATED, AVAILABLE_ONLY, UNCONFIRMED",
    )
    quantity: Decimal = Field(default=Decimal("1.00"), ge=0, description="Item quantity")
    unit: str = Field(default="pcs", max_length=20, description="Item unit of measurement")
    status: str = Field(default="AVAILABLE", max_length=30, description="Item status, e.g. AVAILABLE, IN_USE")
    tags: list[str] = Field(default_factory=list, description="Search and categorization tags")
    item_metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("item_metadata", "metadata"),
        serialization_alias="item_metadata",
        description="Custom item metadata/attributes",
    )

    @field_validator("name")
    @classmethod
    def val_name(cls, v: str) -> str:
        res = clean_item_name(v)
        assert res is not None
        return res

    @field_validator("domain")
    @classmethod
    def val_domain(cls, v: str) -> str:
        res = clean_item_domain(v)
        assert res is not None
        return res

    @field_validator("precision_level")
    @classmethod
    def val_precision_level(cls, v: str) -> str:
        res = clean_precision_level(v)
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
    domain: str | None = Field(default=None, max_length=20, description="Optional explicit domain override")
    container_id: uuid.UUID | None = Field(
        default=None,
        description="Target container ID (can also be derived from route parameter)",
    )

    @field_validator("domain")
    @classmethod
    def val_domain(cls, v: str | None) -> str | None:
        return clean_item_domain(v)


class BatchItemCreate(BaseModel):
    items: list[ItemCreate] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="List of items to create atomically in the target container (1 to 100 items)",
    )
    dry_run: bool = Field(
        default=False,
        description="If true, validates and returns proposed items without persisting to database",
    )


class ItemUpdate(BaseModel):
    container_id: uuid.UUID | None = Field(
        default=None,
        description="New container ID if moving item",
    )
    name: str | None = Field(default=None, min_length=1, max_length=150)
    domain: str | None = Field(default=None, max_length=20)
    template_id: uuid.UUID | None = None
    precision_level: str | None = Field(default=None, max_length=20)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=20)
    status: str | None = Field(default=None, max_length=30)
    tags: list[str] | None = None
    item_metadata: dict[str, Any] | None = Field(
        default=None,
        validation_alias=AliasChoices("item_metadata", "metadata"),
        serialization_alias="item_metadata",
    )

    @field_validator("name")
    @classmethod
    def val_name(cls, v: str | None) -> str | None:
        return clean_item_name(v)

    @field_validator("domain")
    @classmethod
    def val_domain(cls, v: str | None) -> str | None:
        return clean_item_domain(v)

    @field_validator("precision_level")
    @classmethod
    def val_precision_level(cls, v: str | None) -> str | None:
        return clean_precision_level(v)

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
    primary_media_id: uuid.UUID | None = None
    thumbnail_url: str | None = None
    image_url: str | None = None
    primary_media_origin: str | None = None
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


class ItemTemplateCreate(BaseModel):
    name: str | None = Field(default=None, max_length=150)
    domain: str = Field(default="ASSET", max_length=20)
    category: str | None = Field(default=None, max_length=80)
    default_quantity: Decimal = Field(default=Decimal("1.00"), ge=0)
    default_unit: str = Field(default="pcs", max_length=20)
    default_tags: list[str] = Field(default_factory=list)
    default_metadata: dict[str, Any] = Field(default_factory=dict)
    preferred_container_id: uuid.UUID | None = None
    from_item_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def _val_name(cls, v: str | None) -> str | None:
        return clean_item_name(v)

    @field_validator("domain")
    @classmethod
    def _val_domain(cls, v: str) -> str:
        res = clean_template_domain(v)
        assert res is not None
        return res

    @field_validator("default_quantity")
    @classmethod
    def _val_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("default_unit")
    @classmethod
    def _val_unit(cls, v: str) -> str:
        res = clean_unit(v)
        assert res is not None
        return res

    @field_validator("default_tags")
    @classmethod
    def _val_tags(cls, v: list[str]) -> list[str]:
        return clean_tags(v)

    @field_validator("default_metadata")
    @classmethod
    def _val_meta(cls, v: dict[str, Any]) -> dict[str, Any]:
        return clean_metadata(v)


class ItemTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    domain: str | None = Field(default=None, max_length=20)
    category: str | None = Field(default=None, max_length=80)
    default_quantity: Decimal | None = Field(default=None, ge=0)
    default_unit: str | None = Field(default=None, max_length=20)
    default_tags: list[str] | None = None
    default_metadata: dict[str, Any] | None = None
    preferred_container_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def _val_name(cls, v: str | None) -> str | None:
        return clean_item_name(v)

    @field_validator("domain")
    @classmethod
    def _val_domain(cls, v: str | None) -> str | None:
        return clean_template_domain(v)

    @field_validator("default_quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("default_unit")
    @classmethod
    def _val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v)

    @field_validator("default_tags")
    @classmethod
    def _val_tags(cls, v: list[str] | None) -> list[str] | None:
        return clean_tags(v) if v is not None else None

    @field_validator("default_metadata")
    @classmethod
    def _val_meta(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        return clean_metadata(v) if v is not None else None


class ItemTemplateOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    name: str
    domain: str
    category: str | None = None
    default_quantity: Decimal
    default_unit: str
    default_tags: list[str] = Field(default_factory=list)
    default_metadata: dict[str, Any] = Field(default_factory=dict)
    preferred_container_id: uuid.UUID | None = None
    preferred_container_name: str | None = None
    preferred_container_path: str | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class ItemTemplateSeedOut(BaseModel):
    created_count: int
    skipped_count: int
    templates: list[ItemTemplateOut] = Field(default_factory=list)


class LifecycleAlertOut(BaseModel):
    item_id: uuid.UUID
    item_name: str
    domain: str
    alert_type: str  # EXPIRY | SERVICE | WARRANTY | OPENED_PERISHABLE
    expiry_kind: str | None = None
    due_date: str
    days_remaining: int
    severity: str  # OVERDUE | CRITICAL | UPCOMING
    container_id: uuid.UUID
    container_name: str
    container_path: str
    quantity: Decimal
    unit: str
    status: str
    precision_level: str
    opened: bool = False
    linked_task_def_id: uuid.UUID | None = None
    linked_task_instance_id: uuid.UUID | None = None
    linked_task_title: str | None = None


class LifecycleAlertsSummaryOut(BaseModel):
    overdue_count: int = 0
    critical_count: int = 0
    upcoming_count: int = 0
    total_count: int = 0


class LifecycleAlertsResponseOut(BaseModel):
    alerts: list[LifecycleAlertOut] = Field(default_factory=list)
    summary: LifecycleAlertsSummaryOut


class CreateLifecycleTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_type: str | None = Field(default=None, max_length=30)


ContainerTreeOut.model_rebuild()
ContainerDetailOut.model_rebuild()
