from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.tasks import (
    VALID_ASSIGNMENT_MODES,
    VALID_FOLLOWUP_ASSIGNMENT_MODES,
    VALID_INSTANCE_STATUSES,
    VALID_KNOWLEDGE_STATUSES,
    VALID_RECURRENCE_MODES,
)
from app.schemas.common import clean_quantity, clean_unit, ensure_utc_datetime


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
    default_assignee_profile_id: uuid.UUID | None = None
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
    default_assignee_profile_id: uuid.UUID | None = None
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
    default_assignee_profile_id: uuid.UUID | None = None
    last_assigned_member_id: uuid.UUID | None = None
    last_assigned_profile_id: uuid.UUID | None = None
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    recurrence_rule: RecurrenceRuleOut | None = None
    resource_requirements: list[TaskResourceRequirementOut] = Field(default_factory=list)
    follow_up_rules: list[TaskFollowUpRuleOut] = Field(default_factory=list)
    has_low_stock_resources: bool = False
    low_stock_resource_count: int = 0
    primary_media_id: uuid.UUID | None = None
    thumbnail_url: str | None = None
    image_url: str | None = None
    primary_media_origin: str | None = None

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
    beneficiary_profile_id: uuid.UUID | None = None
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
    profile_id: uuid.UUID | None = None


class TaskInstanceOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    task_def_id: uuid.UUID
    assigned_to: uuid.UUID | None = None
    assigned_profile_id: uuid.UUID | None = None
    assigned_display_name: str | None = None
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
    primary_media_id: uuid.UUID | None = None
    thumbnail_url: str | None = None
    image_url: str | None = None
    primary_media_origin: str | None = None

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
    member_profile_id: uuid.UUID | None = None
    points: int = Field(..., ge=1)
    reason: str = Field(..., min_length=1, max_length=255)


class RewardLedgerOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    member_id: uuid.UUID | None = None
    member_profile_id: uuid.UUID | None = None
    member_display_name: str | None = None
    instance_id: uuid.UUID | None = None
    points_delta: int
    reason_code: str | None = None
    reason: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class MemberRewardBalanceOut(BaseModel):
    """
    Household participant reward balance (`PPL-031`, `OD-08`).
    Strictly excludes `email` and `subject_id` — uses `display_name` & `profile_id`.
    """

    member_id: uuid.UUID | None = None
    profile_id: uuid.UUID | None = None
    display_name: str
    profile_kind: str = "RESIDENT"
    is_linked: bool = True
    role_name: str | None = None
    balance: int


class RewardSummaryOut(BaseModel):
    space_id: uuid.UUID
    members: list[MemberRewardBalanceOut] = Field(default_factory=list)
    recent_ledger: list[RewardLedgerOut] = Field(default_factory=list)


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
