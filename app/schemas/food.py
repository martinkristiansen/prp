from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.food import VALID_MEAL_PLAN_STATUSES, VALID_MEAL_SLOTS, VALID_WASTE_REASONS
from app.models.tasks import VALID_KNOWLEDGE_STATUSES
from app.schemas.common import (
    _clean_str_list,
    clean_iso_date_str,
    clean_precision_level,
    clean_quantity,
    clean_tags,
    clean_unit,
    ensure_utc_datetime,
)
from app.schemas.inventory import ItemOut
from app.schemas.procurement import ProcurementItemOut


def clean_waste_reason(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_WASTE_REASONS:
        raise ValueError(
            f"Invalid waste reason '{cleaned}'. Allowed: {sorted(VALID_WASTE_REASONS)}"
        )
    return cleaned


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
    primary_media_origin: str | None = None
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
    primary_media_origin: str | None = None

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
