import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.models.base import Base, SpaceScopedMixin, TimestampMixin
from app.models.tasks import VALID_KNOWLEDGE_STATUSES

VALID_WASTE_REASONS: set[str] = {"EXPIRED", "SPOILED", "LEFTOVERS", "OTHER"}
VALID_MEAL_SLOTS: set[str] = {"BREAKFAST", "LUNCH", "DINNER", "OTHER"}
VALID_MEAL_PLAN_STATUSES: set[str] = {"PLANNED", "COOKED", "SKIPPED"}


class Recipe(SpaceScopedMixin, TimestampMixin, Base):
    __tablename__ = "recipes"
    __table_args__ = (
        CheckConstraint("base_servings >= 1 AND base_servings <= 50", name="ck_recipes_base_servings"),
        CheckConstraint("prep_minutes >= 1", name="ck_recipes_prep_minutes"),
        CheckConstraint(
            "knowledge_status IN ('DRAFT', 'VERIFIED')",
            name="ck_recipes_knowledge_status",
        ),
        CheckConstraint("times_cooked >= 0", name="ck_recipes_times_cooked"),
        Index("idx_recipes_space_archived", "space_id", "is_archived", "title"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)

    base_servings: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    steps: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    equipment_notes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    experience_notes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    knowledge_status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")

    linked_task_def_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_definitions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    times_cooked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_cooked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("space_memberships.id", name="fk_recipes_created_by_membership", ondelete="RESTRICT"),
        nullable=True,
    )

    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        "RecipeIngredient",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeIngredient.sort_order",
    )
    linked_task_def: Mapped["TaskDefinition | None"] = relationship(
        "TaskDefinition", foreign_keys=[linked_task_def_id]
    )

    @validates("title")
    def validate_title(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Recipe title cannot be empty or whitespace only")
            return val
        return value

    @validates("knowledge_status")
    def validate_knowledge_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_KNOWLEDGE_STATUSES:
                raise ValueError(f"Invalid knowledge_status '{value}'. Allowed: {sorted(VALID_KNOWLEDGE_STATUSES)}")
            return val
        return "DRAFT"

    @validates("base_servings")
    def validate_base_servings(self, key, value):
        if value is not None and not (1 <= int(value) <= 50):
            raise ValueError("base_servings must be between 1 and 50")
        return value

    @validates("prep_minutes")
    def validate_prep_minutes(self, key, value):
        if value is not None and int(value) < 1:
            raise ValueError("prep_minutes must be >= 1")
        return value


class RecipeIngredient(SpaceScopedMixin, Base):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_recipe_ing_qty_positive"),
        Index("idx_recipe_ing_space_recipe", "space_id", "recipe_id", "sort_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    ingredient_key: Mapped[str] = mapped_column(String(100), nullable=False)
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"), nullable=True, index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1.00"))
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    is_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    substitute_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    recipe: Mapped["Recipe"] = relationship("Recipe", back_populates="ingredients")
    template: Mapped["ItemTemplate | None"] = relationship("ItemTemplate", foreign_keys=[template_id])

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Ingredient name cannot be empty or whitespace only")
            return val
        return value

    @validates("ingredient_key")
    def validate_ingredient_key(self, key, value):
        if value is not None:
            val = value.strip().lower()
            if not val:
                raise ValueError("ingredient_key cannot be empty")
            return val
        return value

    @validates("quantity")
    def validate_quantity(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val <= 0:
                raise ValueError("Ingredient quantity must be greater than zero")
            return dec_val
        return value


class MealPlanEntry(SpaceScopedMixin, TimestampMixin, Base):
    __tablename__ = "meal_plan_entries"
    __table_args__ = (
        CheckConstraint(
            "meal_slot IN ('BREAKFAST', 'LUNCH', 'DINNER', 'OTHER')",
            name="ck_meal_plan_slot",
        ),
        CheckConstraint("servings >= 1 AND servings <= 50", name="ck_meal_plan_servings"),
        CheckConstraint(
            "status IN ('PLANNED', 'COOKED', 'SKIPPED')",
            name="ck_meal_plan_status",
        ),
        CheckConstraint(
            "recipe_id IS NOT NULL OR custom_title IS NOT NULL",
            name="ck_meal_plan_target_present",
        ),
        Index("idx_meal_plan_space_date", "space_id", "planned_date", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    planned_date: Mapped[str] = mapped_column(String(10), nullable=False)
    meal_slot: Mapped[str] = mapped_column(String(20), nullable=False, default="DINNER")
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    custom_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    servings: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PLANNED")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cooked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("space_memberships.id", name="fk_meal_plan_created_by_membership", ondelete="RESTRICT"),
        nullable=True,
    )

    recipe: Mapped["Recipe | None"] = relationship("Recipe", foreign_keys=[recipe_id])

    @validates("meal_slot")
    def validate_meal_slot(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_MEAL_SLOTS:
                raise ValueError(f"Invalid meal_slot '{value}'. Allowed: {sorted(VALID_MEAL_SLOTS)}")
            return val
        return "DINNER"

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_MEAL_PLAN_STATUSES:
                raise ValueError(f"Invalid meal plan status '{value}'. Allowed: {sorted(VALID_MEAL_PLAN_STATUSES)}")
            return val
        return "PLANNED"

    @validates("servings")
    def validate_servings(self, key, value):
        if value is not None and not (1 <= int(value) <= 50):
            raise ValueError("servings must be between 1 and 50")
        return value
