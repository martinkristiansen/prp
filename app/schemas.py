from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, AliasChoices, field_validator, model_validator

from app.models import (
    VALID_ITEM_STATUSES,
    VALID_KNOWLEDGE_STATUSES,
    VALID_ASSIGNMENT_MODES,
    VALID_RECURRENCE_MODES,
    VALID_FOLLOWUP_ASSIGNMENT_MODES,
    VALID_INSTANCE_STATUSES,
    VALID_PROCUREMENT_STATUSES,
    VALID_PROCUREMENT_SOURCES,
    VALID_TEMPLATE_DOMAINS,
    VALID_ITEM_DOMAINS,
    VALID_PRECISION_LEVELS,
    VALID_WASTE_REASONS,
    VALID_MEAL_SLOTS,
    VALID_MEAL_PLAN_STATUSES,
)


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

def clean_item_domain(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_ITEM_DOMAINS:
        raise ValueError(f"Invalid domain '{cleaned}'. Allowed: {sorted(VALID_ITEM_DOMAINS)}")
    return cleaned


def clean_precision_level(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_PRECISION_LEVELS:
        raise ValueError(
            f"Invalid precision_level '{cleaned}'. Allowed: {sorted(VALID_PRECISION_LEVELS)}"
        )
    return cleaned


def clean_waste_reason(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_WASTE_REASONS:
        raise ValueError(
            f"Invalid waste reason '{cleaned}'. Allowed: {sorted(VALID_WASTE_REASONS)}"
        )
    return cleaned


def clean_iso_date_str(v: str | None, field_name: str = "date") -> str | None:
    if v is None:
        return None
    cleaned = str(v).strip()
    if not cleaned:
        return None
    try:
        parsed = date.fromisoformat(cleaned[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} '{cleaned}'. Expected YYYY-MM-DD.") from exc
    return parsed.isoformat()


def clean_metadata(v: dict[str, Any] | None) -> dict[str, Any]:
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise ValueError("Item metadata must be a dictionary")
    cleaned_dict: dict[str, Any] = dict(v)
    for k in cleaned_dict.keys():
        if not isinstance(k, str) or not k.strip():
            raise ValueError("Metadata keys must be non-empty strings")
        if len(k) > 100:
            raise ValueError("Metadata key cannot exceed 100 characters")

    for date_key in ("expiry_date", "warranty_until", "next_service_date", "opened_at"):
        raw_date = cleaned_dict.get(date_key)
        if raw_date is not None and isinstance(raw_date, str):
            trimmed = raw_date.strip()
            if trimmed:
                clean_iso_date_str(trimmed, field_name=date_key)

    if "estimated_percent" in cleaned_dict and cleaned_dict["estimated_percent"] not in (None, ""):
        try:
            pct = float(cleaned_dict["estimated_percent"])
        except (TypeError, ValueError) as exc:
            raise ValueError("estimated_percent must be a number between 0 and 100") from exc
        if pct < 0 or pct > 100:
            raise ValueError("estimated_percent must be between 0 and 100")

    if "allergens" in cleaned_dict and cleaned_dict["allergens"] is not None:
        raw_allergens = cleaned_dict["allergens"]
        if not isinstance(raw_allergens, list):
            raise ValueError("allergens metadata must be a list of strings")
        cleaned_dict["allergens"] = clean_tags([str(a) for a in raw_allergens])

    try:
        json.dumps(cleaned_dict)
    except (TypeError, OverflowError) as e:
        raise ValueError(f"Item metadata is not JSON serializable: {e}")
    return cleaned_dict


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
    primary_media_id: uuid.UUID | None = None
    thumbnail_url: str | None = None
    image_url: str | None = None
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
        description="Custom item metadata/attributes"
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
        description="Target container ID (can also be derived from route parameter)"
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
        description="List of items to create atomically in the target container (1 to 100 items)"
    )
    dry_run: bool = Field(
        default=False,
        description="If true, validates and returns proposed items without persisting to database"
    )



class ItemUpdate(BaseModel):
    container_id: uuid.UUID | None = Field(
        default=None,
        description="New container ID if moving item"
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
        serialization_alias="item_metadata"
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


# ---------------------------------------------------------------------------
# Task, KCS, Recurrence, Chaining & Reward Schemas (Sprint 2)
# ---------------------------------------------------------------------------

def _clean_string_list(items: list[str] | None) -> list[str]:
    if not items:
        return []
    result: list[str] = []
    for item in items:
        if not isinstance(item, str):
            raise ValueError("Knowledge content items must be strings")
        cleaned = item.strip()
        if cleaned:
            result.append(cleaned)
    return result


class KnowledgeContentSchema(BaseModel):
    steps: list[str] = Field(default_factory=list)
    pitfalls: list[str] = Field(default_factory=list)
    equipment_notes: list[str] = Field(default_factory=list)

    @field_validator("steps", "pitfalls", "equipment_notes")
    @classmethod
    def val_list(cls, v: list[str]) -> list[str]:
        return _clean_string_list(v)


class TaskResourceRequirementInput(BaseModel):
    resource_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    ingredient_key: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, max_length=20)
    quantity_needed: Decimal = Field(default=Decimal("1.00"), ge=0)
    is_consumable: bool = True

    @field_validator("quantity_needed")
    @classmethod
    def val_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("unit")
    @classmethod
    def val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v) if v is not None and v.strip() else None

    @field_validator("ingredient_key")
    @classmethod
    def val_ing_key(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip().lower()
        return cleaned if cleaned else None

    @model_validator(mode="after")
    def _ensure_target(self) -> "TaskResourceRequirementInput":
        if self.resource_id is None and self.template_id is None and not self.ingredient_key:
            raise ValueError(
                "One of resource_id, template_id, or ingredient_key is required on a resource requirement"
            )
        return self


class TaskResourceRequirementOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    task_def_id: uuid.UUID
    resource_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    template_name: str | None = None
    ingredient_key: str | None = None
    quantity_needed: Decimal
    is_consumable: bool
    resource_name: str | None = None
    available_quantity: Decimal | None = None
    unit: str | None = None
    status: str | None = None
    is_low_stock: bool = False
    container_id: uuid.UUID | None = None
    container_name: str | None = None

    model_config = ConfigDict(from_attributes=True)


class RecurrenceRuleInput(BaseModel):
    mode: str = Field(default="FLOATING", max_length=20)
    rrule_string: str | None = Field(default=None, max_length=255)
    interval_days: int | None = Field(default=None, ge=1)
    trigger_condition: str | None = Field(default=None, max_length=255)
    grace_period_days: int = Field(default=2, ge=0)
    is_active: bool = True

    @field_validator("mode")
    @classmethod
    def val_mode(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_RECURRENCE_MODES:
            raise ValueError(f"Invalid recurrence mode '{cleaned}'. Allowed: {sorted(VALID_RECURRENCE_MODES)}")
        return cleaned


class RecurrenceRuleOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    task_def_id: uuid.UUID
    mode: str
    rrule_string: str | None = None
    interval_days: int | None = None
    trigger_condition: str | None = None
    grace_period_days: int
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class TaskFollowUpRuleCreate(BaseModel):
    target_task_def_id: uuid.UUID
    trigger_status: str = Field(default="DONE", max_length=20)
    delay_minutes: int = Field(default=0, ge=0)
    due_window_minutes: int | None = Field(default=None, ge=1)
    assignment_mode: str = Field(default="USE_TARGET_DEFAULT", max_length=30)
    is_optional: bool = False
    sort_order: int = 0

    @field_validator("assignment_mode")
    @classmethod
    def val_assignment_mode(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_FOLLOWUP_ASSIGNMENT_MODES:
            raise ValueError(
                f"Invalid follow-up assignment_mode '{cleaned}'. Allowed: {sorted(VALID_FOLLOWUP_ASSIGNMENT_MODES)}"
            )
        return cleaned

    @field_validator("trigger_status")
    @classmethod
    def val_trigger_status(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_INSTANCE_STATUSES:
            raise ValueError(f"Invalid trigger_status '{cleaned}'.")
        return cleaned


class TaskFollowUpRuleOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    source_task_def_id: uuid.UUID
    target_task_def_id: uuid.UUID
    target_task_title: str | None = None
    trigger_status: str
    delay_minutes: int
    due_window_minutes: int | None = None
    assignment_mode: str
    is_optional: bool
    sort_order: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class TaskDefinitionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    summary: str | None = None
    asset_id: uuid.UUID | None = None
    container_id: uuid.UUID | None = None
    category: str | None = Field(default=None, max_length=100)
    estimated_minutes: int = Field(default=10, ge=1)
    difficulty_weight: int = Field(default=1, ge=1, le=5)
    base_points: int | None = Field(default=None, ge=0)
    knowledge_status: str = Field(default="DRAFT", max_length=20)
    knowledge_content: KnowledgeContentSchema = Field(default_factory=KnowledgeContentSchema)
    default_assignment_mode: str = Field(default="BOUNTY_POOL", max_length=20)
    default_assignee_id: uuid.UUID | None = None
    create_immediate_instance: bool = False
    initial_due_at: datetime | None = None
    recurrence_rule: RecurrenceRuleInput | None = None
    resource_requirements: list[TaskResourceRequirementInput] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def val_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Task title cannot be empty or whitespace only")
        return cleaned

    @field_validator("knowledge_status")
    @classmethod
    def val_knowledge_status(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_KNOWLEDGE_STATUSES:
            raise ValueError(f"Invalid knowledge_status '{cleaned}'.")
        return cleaned

    @field_validator("default_assignment_mode")
    @classmethod
    def val_assignment_mode(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_ASSIGNMENT_MODES:
            raise ValueError(f"Invalid default_assignment_mode '{cleaned}'.")
        return cleaned


class TaskDefinitionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = None
    asset_id: uuid.UUID | None = None
    container_id: uuid.UUID | None = None
    category: str | None = Field(default=None, max_length=100)
    estimated_minutes: int | None = Field(default=None, ge=1)
    difficulty_weight: int | None = Field(default=None, ge=1, le=5)
    base_points: int | None = Field(default=None, ge=0)
    knowledge_status: str | None = Field(default=None, max_length=20)
    knowledge_content: KnowledgeContentSchema | None = None
    default_assignment_mode: str | None = Field(default=None, max_length=20)
    default_assignee_id: uuid.UUID | None = None
    is_archived: bool | None = None
    recurrence_rule: RecurrenceRuleInput | None = None
    resource_requirements: list[TaskResourceRequirementInput] | None = None

    @field_validator("title")
    @classmethod
    def val_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Task title cannot be empty or whitespace only")
        return cleaned

    @field_validator("knowledge_status")
    @classmethod
    def val_knowledge_status(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip().upper()
        if cleaned not in VALID_KNOWLEDGE_STATUSES:
            raise ValueError(f"Invalid knowledge_status '{cleaned}'.")
        return cleaned

    @field_validator("default_assignment_mode")
    @classmethod
    def val_assignment_mode(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip().upper()
        if cleaned not in VALID_ASSIGNMENT_MODES:
            raise ValueError(f"Invalid default_assignment_mode '{cleaned}'.")
        return cleaned


class TaskDefinitionOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    title: str
    summary: str | None = None
    asset_id: uuid.UUID | None = None
    asset_name: str | None = None
    asset_container_id: uuid.UUID | None = None
    container_id: uuid.UUID | None = None
    container_name: str | None = None
    container_path: str | None = None
    category: str | None = None
    estimated_minutes: int
    difficulty_weight: int
    base_points: int
    knowledge_status: str
    knowledge_content: KnowledgeContentSchema = Field(default_factory=KnowledgeContentSchema)
    default_assignment_mode: str
    default_assignee_id: uuid.UUID | None = None
    last_assigned_member_id: uuid.UUID | None = None
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    recurrence_rule: RecurrenceRuleOut | None = None
    resource_requirements: list[TaskResourceRequirementOut] = Field(default_factory=list)
    follow_up_rules: list[TaskFollowUpRuleOut] = Field(default_factory=list)
    has_low_stock_resources: bool = False
    low_stock_resource_count: int = 0

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class KCSCompletionUpdates(BaseModel):
    update_estimate: bool = False
    append_step: str | list[str] | None = None
    append_pitfall: str | list[str] | None = None
    append_equipment_note: str | list[str] | None = None
    mark_verified: bool = False


class TaskInstanceCompleteInput(BaseModel):
    member_id: uuid.UUID | None = None
    actual_minutes: int | None = Field(default=None, ge=1)
    completion_notes: str | None = None
    kcs_updates: KCSCompletionUpdates | None = None
    triggered_optional_rules: list[uuid.UUID] = Field(default_factory=list)
    update_estimate: bool = False
    append_step: str | list[str] | None = None
    append_pitfall: str | list[str] | None = None
    append_equipment_note: str | list[str] | None = None
    mark_verified: bool = False


class TaskInstanceSnoozeInput(BaseModel):
    due_at: datetime | None = None
    snooze_minutes: int | None = Field(default=None, ge=1)


class TaskInstanceSkipInput(BaseModel):
    reason: str | None = None


class TaskInstanceClaimInput(BaseModel):
    member_id: uuid.UUID | None = None


class TaskInstanceOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    task_def_id: uuid.UUID
    assigned_to: uuid.UUID | None = None
    assigned_to_email: str | None = None
    status: str
    parent_instance_id: uuid.UUID | None = None
    chain_root_id: uuid.UUID | None = None
    available_at: datetime
    due_at: datetime | None = None
    completed_at: datetime | None = None
    actual_minutes: int | None = None
    completion_notes: str | None = None
    created_at: datetime
    task_title: str | None = None
    task_summary: str | None = None
    category: str | None = None
    estimated_minutes: int | None = None
    difficulty_weight: int | None = None
    base_points: int | None = None
    knowledge_status: str | None = None
    knowledge_content: KnowledgeContentSchema | None = None
    asset_id: uuid.UUID | None = None
    asset_name: str | None = None
    asset_container_id: uuid.UUID | None = None
    container_id: uuid.UUID | None = None
    container_name: str | None = None
    container_path: str | None = None
    parent_task_title: str | None = None
    is_chained_deadline_bonus_eligible: bool = False
    resource_requirements: list[TaskResourceRequirementOut] = Field(default_factory=list)
    optional_follow_ups: list[TaskFollowUpRuleOut] = Field(default_factory=list)
    has_low_stock_resources: bool = False
    low_stock_resource_count: int = 0

    model_config = ConfigDict(from_attributes=True)

    @field_validator("available_at", "created_at", mode="after")
    @classmethod
    def _val_req_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)

    @field_validator("due_at", "completed_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class RewardRedeemInput(BaseModel):
    member_id: uuid.UUID | None = None
    points: int = Field(..., ge=1)
    reason: str = Field(..., min_length=1, max_length=255)


class RewardLedgerOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    member_id: uuid.UUID
    member_email: str | None = None
    instance_id: uuid.UUID | None = None
    points_delta: int
    reason: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class MemberRewardBalanceOut(BaseModel):
    member_id: uuid.UUID
    email: str
    subject_id: str | None = None
    role_name: str | None = None
    balance: int


class RewardSummaryOut(BaseModel):
    space_id: uuid.UUID
    members: list[MemberRewardBalanceOut] = Field(default_factory=list)
    recent_ledger: list[RewardLedgerOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Procurement & Restock Schemas (EPIC 3)
# ---------------------------------------------------------------------------


def clean_currency(v: str | None) -> str:
    if v is None:
        return "NOK"
    cleaned = v.strip().upper()
    if len(cleaned) != 3 or not cleaned.isalpha():
        raise ValueError("currency must be a 3-letter ISO code (e.g. NOK)")
    return cleaned


def clean_money(v: Decimal | None) -> Decimal | None:
    if v is None:
        return None
    if v < 0:
        raise ValueError("Price cannot be negative")
    if not v.is_finite():
        raise ValueError("Price must be a finite number")
    if v >= Decimal("10000000000"):
        raise ValueError("Price exceeds maximum supported limit")
    return v.quantize(Decimal("0.01"))


def clean_procurement_status(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_PROCUREMENT_STATUSES:
        raise ValueError(f"Invalid status '{cleaned}'. Allowed: {sorted(VALID_PROCUREMENT_STATUSES)}")
    return cleaned


def clean_procurement_source(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_PROCUREMENT_SOURCES:
        raise ValueError(f"Invalid source '{cleaned}'. Allowed: {sorted(VALID_PROCUREMENT_SOURCES)}")
    return cleaned


class ProcurementItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    status: str = Field(default="PLANNED", max_length=20)
    source: str = Field(default="MANUAL", max_length=30)
    domain: str | None = Field(default=None, max_length=20)
    quantity: Decimal = Field(default=Decimal("1.00"), ge=0)
    unit: str = Field(default="pcs", max_length=20)
    category: str | None = Field(default=None, max_length=80)
    linked_item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    preferred_container_id: uuid.UUID | None = None
    estimated_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="NOK", max_length=3)
    notes: str | None = None

    @field_validator("domain")
    @classmethod
    def _val_domain(cls, v: str | None) -> str | None:
        return clean_item_domain(v)

    @field_validator("title")
    @classmethod
    def _val_title(cls, v: str) -> str:
        res = clean_item_name(v)
        assert res is not None
        return res

    @field_validator("status")
    @classmethod
    def _val_status(cls, v: str) -> str:
        res = clean_procurement_status(v)
        assert res is not None
        return res

    @field_validator("source")
    @classmethod
    def _val_source(cls, v: str) -> str:
        res = clean_procurement_source(v)
        assert res is not None
        return res

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str) -> str:
        res = clean_unit(v)
        assert res is not None
        return res

    @field_validator("estimated_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str) -> str:
        return clean_currency(v)


class ProcurementItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=150)
    status: str | None = Field(default=None, max_length=20)
    domain: str | None = Field(default=None, max_length=20)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=20)
    category: str | None = Field(default=None, max_length=80)
    linked_item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    preferred_container_id: uuid.UUID | None = None
    estimated_price: Decimal | None = Field(default=None, ge=0)
    actual_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    notes: str | None = None

    @field_validator("domain")
    @classmethod
    def _val_domain(cls, v: str | None) -> str | None:
        return clean_item_domain(v)

    @field_validator("title")
    @classmethod
    def _val_title(cls, v: str | None) -> str | None:
        return clean_item_name(v)

    @field_validator("status")
    @classmethod
    def _val_status(cls, v: str | None) -> str | None:
        return clean_procurement_status(v)

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v)

    @field_validator("estimated_price", "actual_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str | None) -> str | None:
        return clean_currency(v) if v is not None else None


class ProcurementItemOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    title: str
    status: str
    source: str
    domain: str | None = None
    quantity: Decimal
    unit: str
    category: str | None = None
    linked_item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    linked_item_name: str | None = None
    linked_item_quantity: Decimal | None = None
    linked_item_unit: str | None = None
    linked_item_status: str | None = None
    preferred_container_id: uuid.UUID | None = None
    preferred_container_name: str | None = None
    preferred_container_path: str | None = None
    source_task_instance_id: uuid.UUID | None = None
    trip_id: uuid.UUID | None = None
    estimated_price: Decimal | None = None
    actual_price: Decimal | None = None
    currency: str
    notes: str | None = None
    purchased_at: datetime | None = None
    received_at: datetime | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_req_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)

    @field_validator("purchased_at", "received_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class ProcurementSummaryOut(BaseModel):
    suggested_count: int = 0
    planned_count: int = 0
    in_cart_count: int = 0
    purchased_count: int = 0
    received_count: int = 0
    estimated_total: Decimal = Decimal("0.00")
    currency: str = "NOK"


class ProcurementListOut(BaseModel):
    items: list[ProcurementItemOut] = Field(default_factory=list)
    summary: ProcurementSummaryOut


class CompleteTripItemOverride(BaseModel):
    procurement_item_id: uuid.UUID
    quantity: Decimal | None = Field(default=None, ge=0)
    actual_price: Decimal | None = Field(default=None, ge=0)
    target_container_id: uuid.UUID | None = None
    expiry_date: str | None = None
    create_new_lot: bool = False

    @field_validator("expiry_date")
    @classmethod
    def _val_expiry(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="expiry_date")

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("actual_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)


class CompleteTripRequest(BaseModel):
    item_ids: list[uuid.UUID] | None = None
    store_name: str | None = Field(default=None, max_length=120)
    total_actual_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="NOK", max_length=3)
    notes: str | None = None
    auto_receive: bool = True
    default_container_id: uuid.UUID | None = None
    item_overrides: list[CompleteTripItemOverride] = Field(default_factory=list)

    @field_validator("total_actual_price")
    @classmethod
    def _val_total_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str) -> str:
        return clean_currency(v)


class ShoppingTripOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    store_name: str | None = None
    total_actual_price: Decimal | None = None
    currency: str
    notes: str | None = None
    completed_by: uuid.UUID | None = None
    completed_at: datetime
    created_at: datetime
    item_count: int = 0

    model_config = ConfigDict(from_attributes=True)

    @field_validator("completed_at", "created_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class CompleteTripResponse(BaseModel):
    trip: ShoppingTripOut
    items: list[ProcurementItemOut] = Field(default_factory=list)
    purchased_count: int
    received_count: int
    pending_receive_count: int


class ReceiveProcurementItemRequest(BaseModel):
    container_id: uuid.UUID | None = None
    quantity: Decimal | None = Field(default=None, ge=0)
    actual_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    expiry_date: str | None = None
    create_new_lot: bool = False

    @field_validator("expiry_date")
    @classmethod
    def _val_expiry(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="expiry_date")

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("actual_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str | None) -> str | None:
        return clean_currency(v) if v is not None else None


# ---------------------------------------------------------------------------
# Item Template Schemas (PRP-CAP-021)
# ---------------------------------------------------------------------------


def clean_template_domain(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_TEMPLATE_DOMAINS:
        raise ValueError(f"Invalid domain '{cleaned}'. Allowed: {sorted(VALID_TEMPLATE_DOMAINS)}")
    return cleaned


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


# ---------------------------------------------------------------------------
# Proactive Lifecycle Alerts (PRP-CAP-020) & Food Inventory (PRP-CAP-033)
# ---------------------------------------------------------------------------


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
    alert_type: str | None = Field(default=None, max_length=30)


class FoodLotOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    container_id: uuid.UUID
    container_name: str
    container_path: str
    name: str
    domain: str
    template_id: uuid.UUID | None = None
    ingredient_key: str
    precision_level: str
    quantity: Decimal
    unit: str
    status: str
    tags: list[str] = Field(default_factory=list)
    item_metadata: dict[str, Any] = Field(default_factory=dict)
    expiry_date: str | None = None
    expiry_kind: str | None = None
    days_remaining: int | None = None
    expiry_severity: str | None = None  # OVERDUE | CRITICAL | UPCOMING | OK | None
    opened: bool = False
    opened_at: str | None = None
    perishable: bool = True
    estimated_percent: int | None = None
    food_category: str | None = None
    allergen_state: str  # UNKNOWN | DECLARED_UNVERIFIED | VERIFIED_CONTAINS | VERIFIED_NONE
    allergens: list[str] = Field(default_factory=list)
    primary_media_id: uuid.UUID | None = None
    thumbnail_url: str | None = None
    image_url: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class FoodIngredientGroupOut(BaseModel):
    ingredient_key: str
    display_name: str
    template_id: uuid.UUID | None = None
    lot_count: int
    opened_count: int = 0
    total_quantity: Decimal | None = None
    canonical_unit: str | None = None
    has_mixed_units: bool = False
    earliest_expiry: str | None = None
    days_remaining: int | None = None
    worst_severity: str | None = None
    allergen_state: str
    allergens: list[str] = Field(default_factory=list)
    precision_levels: list[str] = Field(default_factory=list)
    lots: list[FoodLotOut] = Field(default_factory=list)


class FoodLocationGroupOut(BaseModel):
    container_id: uuid.UUID
    container_name: str
    container_path: str
    container_type: str
    item_count: int
    attention_count: int = 0
    lots: list[FoodLotOut] = Field(default_factory=list)


class FoodOverviewSummaryOut(BaseModel):
    total_lots: int = 0
    ingredient_count: int = 0
    overdue_count: int = 0
    critical_count: int = 0
    upcoming_count: int = 0
    unconfirmed_count: int = 0
    opened_count: int = 0
    consumed_events_30d: int = 0
    waste_events_30d: int = 0


class FoodOverviewOut(BaseModel):
    items: list[FoodLotOut] = Field(default_factory=list)
    ingredient_groups: list[FoodIngredientGroupOut] = Field(default_factory=list)
    locations: list[FoodLocationGroupOut] = Field(default_factory=list)
    attention_items: list[FoodLotOut] = Field(default_factory=list)
    summary: FoodOverviewSummaryOut


class FoodConsumeRequest(BaseModel):
    item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    ingredient_key: str | None = Field(default=None, max_length=100)
    quantity: Decimal | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=20)
    consume_all: bool = False
    notes: str | None = None

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v) if v is not None and v.strip() else None

    @field_validator("ingredient_key")
    @classmethod
    def _val_ing(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip().lower()
        return c if c else None

    @model_validator(mode="after")
    def _ensure_target(self) -> "FoodConsumeRequest":
        if self.item_id is None and self.template_id is None and not self.ingredient_key:
            raise ValueError("One of item_id, template_id, or ingredient_key is required")
        return self


class FoodConsumeLotChangeOut(BaseModel):
    item_id: uuid.UUID
    item_name: str
    deducted_quantity: Decimal
    unit: str
    remaining_quantity: Decimal
    status: str


class FoodConsumeResponseOut(BaseModel):
    lots_updated: list[FoodConsumeLotChangeOut] = Field(default_factory=list)
    remaining_requested: Decimal = Decimal("0.00")
    restock_suggested: bool = False


class FoodWasteRequest(BaseModel):
    quantity: Decimal | None = Field(default=None, gt=0)
    waste_all: bool = True
    reason: str = Field(default="EXPIRED", max_length=20)
    notes: str | None = None

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("reason")
    @classmethod
    def _val_reason(cls, v: str) -> str:
        res = clean_waste_reason(v)
        assert res is not None
        return res


class FoodPrecisionUpdateRequest(BaseModel):
    precision_level: str = Field(..., max_length=20)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=20)
    estimated_percent: int | None = Field(default=None, ge=0, le=100)

    @field_validator("precision_level")
    @classmethod
    def _val_prec(cls, v: str) -> str:
        res = clean_precision_level(v)
        assert res is not None
        return res

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v) if v is not None and v.strip() else None


class FoodOpenRequest(BaseModel):
    opened: bool = True
    opened_at: str | None = None
    expiry_date: str | None = None

    @field_validator("opened_at")
    @classmethod
    def _val_opened_at(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="opened_at")

    @field_validator("expiry_date")
    @classmethod
    def _val_expiry_date(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="expiry_date")


# ---------------------------------------------------------------------------
# Recipes & Meal Planning Schemas (EPIC 5 — PRP-CAP-034)
# ---------------------------------------------------------------------------


def clean_meal_slot(v: str | None) -> str:
    val = (v or "DINNER").strip().upper()
    if val not in VALID_MEAL_SLOTS:
        raise ValueError(f"Invalid meal_slot '{v}'. Allowed: {sorted(VALID_MEAL_SLOTS)}")
    return val


def clean_meal_plan_status(v: str | None) -> str:
    val = (v or "PLANNED").strip().upper()
    if val not in VALID_MEAL_PLAN_STATUSES:
        raise ValueError(f"Invalid meal plan status '{v}'. Allowed: {sorted(VALID_MEAL_PLAN_STATUSES)}")
    return val


def _clean_str_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    result: list[str] = []
    for item in values:
        cleaned = str(item).strip()
        if cleaned:
            result.append(cleaned)
    return result


class RecipeIngredientInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    ingredient_key: str | None = Field(default=None, max_length=100)
    template_id: uuid.UUID | None = None
    quantity: Decimal = Field(default=Decimal("1.00"), gt=Decimal("0"))
    unit: str = Field(default="pcs", max_length=20)
    is_optional: bool = False
    substitute_note: str | None = Field(default=None, max_length=200)
    sort_order: int = Field(default=0, ge=0)

    @field_validator("name")
    @classmethod
    def _val_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Ingredient name cannot be empty")
        return cleaned

    @field_validator("ingredient_key")
    @classmethod
    def _val_key(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip().lower()
        return c if c else None

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str | None) -> str:
        return clean_unit(v) or "pcs"

    @field_validator("substitute_note")
    @classmethod
    def _val_sub_note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip()
        return c if c else None


class RecipeCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    summary: str | None = None
    category: str | None = Field(default=None, max_length=80)
    base_servings: int = Field(default=4, ge=1, le=50)
    prep_minutes: int = Field(default=20, ge=1)
    steps: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    equipment_notes: list[str] = Field(default_factory=list)
    experience_notes: list[str] = Field(default_factory=list)
    knowledge_status: str = Field(default="DRAFT", max_length=20)
    linked_task_def_id: uuid.UUID | None = None
    ingredients: list[RecipeIngredientInput] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def _val_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Recipe title cannot be empty or whitespace only")
        return cleaned

    @field_validator("category")
    @classmethod
    def _val_cat(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip()
        return c if c else None

    @field_validator("steps", "equipment_notes", "experience_notes")
    @classmethod
    def _val_str_lists(cls, v: list[str]) -> list[str]:
        return _clean_str_list(v)

    @field_validator("tags")
    @classmethod
    def _val_tags(cls, v: list[str]) -> list[str]:
        return clean_tags(v) or []

    @field_validator("knowledge_status")
    @classmethod
    def _val_ks(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_KNOWLEDGE_STATUSES:
            raise ValueError(f"Invalid knowledge_status '{v}'.")
        return cleaned


class RecipeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = None
    category: str | None = Field(default=None, max_length=80)
    base_servings: int | None = Field(default=None, ge=1, le=50)
    prep_minutes: int | None = Field(default=None, ge=1)
    steps: list[str] | None = None
    tags: list[str] | None = None
    equipment_notes: list[str] | None = None
    experience_notes: list[str] | None = None
    knowledge_status: str | None = Field(default=None, max_length=20)
    linked_task_def_id: uuid.UUID | None = None
    is_archived: bool | None = None
    ingredients: list[RecipeIngredientInput] | None = None

    @field_validator("title")
    @classmethod
    def _val_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Recipe title cannot be empty or whitespace only")
        return cleaned

    @field_validator("category")
    @classmethod
    def _val_cat(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip()
        return c if c else None

    @field_validator("steps", "equipment_notes", "experience_notes")
    @classmethod
    def _val_str_lists(cls, v: list[str] | None) -> list[str] | None:
        return _clean_str_list(v) if v is not None else None

    @field_validator("tags")
    @classmethod
    def _val_tags(cls, v: list[str] | None) -> list[str] | None:
        return clean_tags(v) if v is not None else None

    @field_validator("knowledge_status")
    @classmethod
    def _val_ks(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip().upper()
        if cleaned not in VALID_KNOWLEDGE_STATUSES:
            raise ValueError(f"Invalid knowledge_status '{v}'.")
        return cleaned


class RecipeIngredientOut(BaseModel):
    id: uuid.UUID
    recipe_id: uuid.UUID
    name: str
    ingredient_key: str
    template_id: uuid.UUID | None = None
    quantity: Decimal
    unit: str
    is_optional: bool
    substitute_note: str | None = None
    sort_order: int

    scaled_quantity: Decimal = Decimal("0.00")
    available_quantity: Decimal = Decimal("0.00")
    missing_quantity: Decimal = Decimal("0.00")
    stock_status: str = "MISSING"
    has_expiring_lot: bool = False
    allergen_state: str = "UNKNOWN"
    allergens: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class RecipeOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    title: str
    summary: str | None = None
    category: str | None = None
    base_servings: int
    target_servings: int = 4
    prep_minutes: int
    steps: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    equipment_notes: list[str] = Field(default_factory=list)
    experience_notes: list[str] = Field(default_factory=list)
    knowledge_status: str
    linked_task_def_id: uuid.UUID | None = None
    linked_task_title: str | None = None
    times_cooked: int = 0
    last_cooked_at: datetime | None = None
    is_archived: bool = False
    created_at: datetime
    updated_at: datetime

    ingredients: list[RecipeIngredientOut] = Field(default_factory=list)
    can_cook_now: bool = False
    missing_required_count: int = 0
    uncertain_required_count: int = 0
    available_required_count: int = 0
    coverage_ratio: float = 0.0
    expiring_lots_used_count: int = 0
    expiring_lot_names: list[str] = Field(default_factory=list)
    allergen_verification_state: str = "INCOMPLETE"
    known_allergens: list[str] = Field(default_factory=list)
    primary_media_id: uuid.UUID | None = None
    thumbnail_url: str | None = None
    image_url: str | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)

    @field_validator("last_cooked_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class RecipeShopMissingRequest(BaseModel):
    servings: int | None = Field(default=None, ge=1, le=50)
    include_uncertain: bool = False
    include_optional: bool = False


class ShopMissingResponseOut(BaseModel):
    created_count: int = 0
    updated_count: int = 0
    skipped_count: int = 0
    items: list[ProcurementItemOut] = Field(default_factory=list)


class RecipeCookOverrideInput(BaseModel):
    ingredient_id: uuid.UUID | None = None
    ingredient_key: str | None = Field(default=None, max_length=100)
    quantity: Decimal = Field(..., ge=Decimal("0"))
    unit: str | None = Field(default=None, max_length=20)
    skip: bool = False

    @field_validator("ingredient_key")
    @classmethod
    def _val_key(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip().lower()
        return c if c else None

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v) if v is not None and v.strip() else None


class RecipeCookRequest(BaseModel):
    servings: int | None = Field(default=None, ge=1, le=50)
    overrides: list[RecipeCookOverrideInput] = Field(default_factory=list)
    meal_plan_entry_id: uuid.UUID | None = None
    new_experience_note: str | None = None
    mark_verified: bool = False
    create_leftover: bool = False
    leftover_name: str | None = Field(default=None, max_length=150)
    leftover_quantity: Decimal = Field(default=Decimal("1.00"), gt=Decimal("0"))
    leftover_unit: str = Field(default="porsjon", max_length=20)
    leftover_container_id: uuid.UUID | None = None
    leftover_expiry_days: int = Field(default=3, ge=1, le=365)

    @field_validator("leftover_quantity")
    @classmethod
    def _val_lo_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("leftover_unit")
    @classmethod
    def _val_lo_unit(cls, v: str | None) -> str:
        return clean_unit(v) or "porsjon"

    @field_validator("leftover_name", "new_experience_note")
    @classmethod
    def _val_strings(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip()
        return c if c else None


class RecipeCookResponseOut(BaseModel):
    recipe: RecipeOut
    lot_changes: list[FoodConsumeLotChangeOut] = Field(default_factory=list)
    leftover_item: ItemOut | None = None
    meal_plan_entry_id: uuid.UUID | None = None


class RecipeCreateTaskRequest(BaseModel):
    servings: int | None = Field(default=None, ge=1, le=50)
    due_at: datetime | None = None


class RecipeCreateTaskResponseOut(BaseModel):
    created_definition: bool
    created_instance: bool
    task_definition_id: uuid.UUID
    task_instance_id: uuid.UUID
    task_title: str


class MealPlanEntryCreate(BaseModel):
    planned_date: str = Field(..., min_length=10, max_length=10)
    meal_slot: str = Field(default="DINNER", max_length=20)
    recipe_id: uuid.UUID | None = None
    custom_title: str | None = Field(default=None, max_length=200)
    servings: int = Field(default=4, ge=1, le=50)
    notes: str | None = None

    @field_validator("planned_date")
    @classmethod
    def _val_date(cls, v: str) -> str:
        res = clean_iso_date_str(v, field_name="planned_date")
        assert res is not None
        return res

    @field_validator("meal_slot")
    @classmethod
    def _val_slot(cls, v: str) -> str:
        return clean_meal_slot(v)

    @field_validator("custom_title")
    @classmethod
    def _val_ct(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip()
        return c if c else None

    @model_validator(mode="after")
    def _ensure_target(self) -> "MealPlanEntryCreate":
        if self.recipe_id is None and not self.custom_title:
            raise ValueError("Either recipe_id or custom_title is required")
        return self


class MealPlanEntryUpdate(BaseModel):
    planned_date: str | None = Field(default=None, min_length=10, max_length=10)
    meal_slot: str | None = Field(default=None, max_length=20)
    recipe_id: uuid.UUID | None = None
    custom_title: str | None = Field(default=None, max_length=200)
    servings: int | None = Field(default=None, ge=1, le=50)
    status: str | None = Field(default=None, max_length=20)
    notes: str | None = None

    @field_validator("planned_date")
    @classmethod
    def _val_date(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="planned_date") if v is not None else None

    @field_validator("meal_slot")
    @classmethod
    def _val_slot(cls, v: str | None) -> str | None:
        return clean_meal_slot(v) if v is not None else None

    @field_validator("status")
    @classmethod
    def _val_status(cls, v: str | None) -> str | None:
        return clean_meal_plan_status(v) if v is not None else None

    @field_validator("custom_title")
    @classmethod
    def _val_ct(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip()
        return c if c else None


class MealPlanEntryOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    planned_date: str
    meal_slot: str
    recipe_id: uuid.UUID | None = None
    custom_title: str | None = None
    servings: int
    status: str
    notes: str | None = None
    cooked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    recipe_title: str | None = None
    prep_minutes: int | None = None
    can_cook_now: bool = False
    missing_required_count: int = 0

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)

    @field_validator("cooked_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class MealPlanShopMissingRequest(BaseModel):
    date_from: str | None = None
    date_to: str | None = None
    include_uncertain: bool = False

    @field_validator("date_from", "date_to")
    @classmethod
    def _val_dates(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="date") if v is not None else None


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


# ---------------------------------------------------------------------------
# Media & Data Quality Quests Schemas (EPIC UX-2 — PRP-CAP-023B & PRP-CAP-022)
# ---------------------------------------------------------------------------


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


class DataQualityQuestOut(BaseModel):
    quest_key: str
    track: str
    milestone_target: int
    current_count: int
    progress_percent: int
    points_reward: int
    status: str  # IN_PROGRESS | CLAIMABLE | CLAIMED
    target_module: str  # inventory | food | tasks


class QuestsOverviewOut(BaseModel):
    quests: list[DataQualityQuestOut] = Field(default_factory=list)
    claimable_count: int = 0
    claimed_count: int = 0


# Rebuild self-referencing models after all schema definitions
ContainerTreeOut.model_rebuild()
ContainerDetailOut.model_rebuild()
