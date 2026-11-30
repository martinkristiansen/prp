from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, AliasChoices, field_validator

from app.models import (
    VALID_ITEM_STATUSES,
    VALID_KNOWLEDGE_STATUSES,
    VALID_ASSIGNMENT_MODES,
    VALID_RECURRENCE_MODES,
    VALID_FOLLOWUP_ASSIGNMENT_MODES,
    VALID_INSTANCE_STATUSES,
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
    resource_id: uuid.UUID
    quantity_needed: Decimal = Field(default=Decimal("1.00"), ge=0)
    is_consumable: bool = True

    @field_validator("quantity_needed")
    @classmethod
    def val_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res


class TaskResourceRequirementOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    task_def_id: uuid.UUID
    resource_id: uuid.UUID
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


# Rebuild self-referencing models after all schema definitions
ContainerTreeOut.model_rebuild()
ContainerDetailOut.model_rebuild()
