"""add recipes, recipe_ingredients and meal_plan_entries tables (EPIC 5)

Revision ID: 008_recipes_meal_mvp
Revises: 007_food_inventory_lifecycle
Create Date: 2026-12-01 14:20:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "008_recipes_meal_mvp"
down_revision: Union[str, None] = "007_food_inventory_lifecycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "recipes" not in existing_tables:
        op.create_table(
            "recipes",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("category", sa.String(length=80), nullable=True),
            sa.Column("base_servings", sa.Integer(), nullable=False, server_default="4"),
            sa.Column("prep_minutes", sa.Integer(), nullable=False, server_default="20"),
            sa.Column("steps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("equipment_notes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("experience_notes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("knowledge_status", sa.String(length=20), nullable=False, server_default="DRAFT"),
            sa.Column("linked_task_def_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("times_cooked", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_cooked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("base_servings >= 1 AND base_servings <= 50", name="ck_recipes_base_servings"),
            sa.CheckConstraint("prep_minutes >= 1", name="ck_recipes_prep_minutes"),
            sa.CheckConstraint(
                "knowledge_status IN ('DRAFT', 'VERIFIED')",
                name="ck_recipes_knowledge_status",
            ),
            sa.CheckConstraint("times_cooked >= 0", name="ck_recipes_times_cooked"),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["linked_task_def_id"], ["task_definitions.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_recipes_space_id"), "recipes", ["space_id"], unique=False)
        op.create_index(op.f("ix_recipes_linked_task_def_id"), "recipes", ["linked_task_def_id"], unique=False)
        op.create_index(
            "idx_recipes_space_archived",
            "recipes",
            ["space_id", "is_archived", "title"],
            unique=False,
        )

    if "recipe_ingredients" not in existing_tables:
        op.create_table(
            "recipe_ingredients",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("name", sa.String(length=150), nullable=False),
            sa.Column("ingredient_key", sa.String(length=100), nullable=False),
            sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("quantity", sa.Numeric(precision=10, scale=2), nullable=False, server_default="1.00"),
            sa.Column("unit", sa.String(length=20), nullable=False, server_default="pcs"),
            sa.Column("is_optional", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("substitute_note", sa.String(length=200), nullable=True),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.CheckConstraint("quantity > 0", name="ck_recipe_ing_qty_positive"),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["template_id"], ["item_templates.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_recipe_ingredients_space_id"), "recipe_ingredients", ["space_id"], unique=False
        )
        op.create_index(
            op.f("ix_recipe_ingredients_recipe_id"), "recipe_ingredients", ["recipe_id"], unique=False
        )
        op.create_index(
            op.f("ix_recipe_ingredients_template_id"), "recipe_ingredients", ["template_id"], unique=False
        )
        op.create_index(
            "idx_recipe_ing_space_recipe",
            "recipe_ingredients",
            ["space_id", "recipe_id", "sort_order"],
            unique=False,
        )

    if "meal_plan_entries" not in existing_tables:
        op.create_table(
            "meal_plan_entries",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("planned_date", sa.String(length=10), nullable=False),
            sa.Column("meal_slot", sa.String(length=20), nullable=False, server_default="DINNER"),
            sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("custom_title", sa.String(length=200), nullable=True),
            sa.Column("servings", sa.Integer(), nullable=False, server_default="4"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PLANNED"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("cooked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "meal_slot IN ('BREAKFAST', 'LUNCH', 'DINNER', 'OTHER')",
                name="ck_meal_plan_slot",
            ),
            sa.CheckConstraint("servings >= 1 AND servings <= 50", name="ck_meal_plan_servings"),
            sa.CheckConstraint(
                "status IN ('PLANNED', 'COOKED', 'SKIPPED')",
                name="ck_meal_plan_status",
            ),
            sa.CheckConstraint(
                "recipe_id IS NOT NULL OR custom_title IS NOT NULL",
                name="ck_meal_plan_target_present",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_meal_plan_entries_space_id"), "meal_plan_entries", ["space_id"], unique=False
        )
        op.create_index(
            op.f("ix_meal_plan_entries_recipe_id"), "meal_plan_entries", ["recipe_id"], unique=False
        )
        op.create_index(
            "idx_meal_plan_space_date",
            "meal_plan_entries",
            ["space_id", "planned_date", "status"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "meal_plan_entries" in existing_tables:
        op.drop_index("idx_meal_plan_space_date", table_name="meal_plan_entries")
        op.drop_index(op.f("ix_meal_plan_entries_recipe_id"), table_name="meal_plan_entries")
        op.drop_index(op.f("ix_meal_plan_entries_space_id"), table_name="meal_plan_entries")
        op.drop_table("meal_plan_entries")

    if "recipe_ingredients" in existing_tables:
        op.drop_index("idx_recipe_ing_space_recipe", table_name="recipe_ingredients")
        op.drop_index(op.f("ix_recipe_ingredients_template_id"), table_name="recipe_ingredients")
        op.drop_index(op.f("ix_recipe_ingredients_recipe_id"), table_name="recipe_ingredients")
        op.drop_index(op.f("ix_recipe_ingredients_space_id"), table_name="recipe_ingredients")
        op.drop_table("recipe_ingredients")

    if "recipes" in existing_tables:
        op.drop_index("idx_recipes_space_archived", table_name="recipes")
        op.drop_index(op.f("ix_recipes_linked_task_def_id"), table_name="recipes")
        op.drop_index(op.f("ix_recipes_space_id"), table_name="recipes")
        op.drop_table("recipes")
