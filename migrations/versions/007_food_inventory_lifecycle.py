"""add food inventory, lifecycle precision and generic resource requirement columns (EPIC 4)

Revision ID: 007_food_inventory_lifecycle
Revises: 006_item_templates
Create Date: 2026-12-01 08:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "007_food_inventory_lifecycle"
down_revision: Union[str, None] = "006_item_templates"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    # 1. items: add domain, template_id, precision_level + constraints/indexes
    item_cols = {c["name"] for c in insp.get_columns("items")}
    item_indexes = {idx["name"] for idx in insp.get_indexes("items")}

    with op.batch_alter_table("items", recreate=recreate_mode) as batch_op:
        if "domain" not in item_cols:
            batch_op.add_column(
                sa.Column("domain", sa.String(length=20), nullable=False, server_default="ASSET")
            )
            batch_op.create_check_constraint(
                "ck_items_domain",
                "domain IN ('ASSET', 'CONSUMABLE', 'FOOD')",
            )
        if "template_id" not in item_cols:
            batch_op.add_column(
                sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_items_template_id",
                "item_templates",
                ["template_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "precision_level" not in item_cols:
            batch_op.add_column(
                sa.Column(
                    "precision_level",
                    sa.String(length=20),
                    nullable=False,
                    server_default="CONFIRMED",
                )
            )
            batch_op.create_check_constraint(
                "ck_items_precision_level",
                "precision_level IN ('CONFIRMED', 'ESTIMATED', 'AVAILABLE_ONLY', 'UNCONFIRMED')",
            )

    # Refresh inspector after batch rebuild
    insp = sa.inspect(bind)
    item_indexes = {idx["name"] for idx in insp.get_indexes("items")}
    if op.f("ix_items_template_id") not in item_indexes:
        op.create_index(op.f("ix_items_template_id"), "items", ["template_id"], unique=False)
    if "idx_items_space_domain" not in item_indexes:
        op.create_index("idx_items_space_domain", "items", ["space_id", "domain"], unique=False)

    # 2. task_resource_requirements: nullable resource_id + template_id, ingredient_key, unit
    trr_cols = {c["name"]: c for c in insp.get_columns("task_resource_requirements")}
    with op.batch_alter_table("task_resource_requirements", recreate=recreate_mode) as batch_op:
        if "resource_id" in trr_cols and not trr_cols["resource_id"].get("nullable", True):
            batch_op.alter_column(
                "resource_id",
                existing_type=postgresql.UUID(as_uuid=True),
                nullable=True,
            )
        if "template_id" not in trr_cols:
            batch_op.add_column(
                sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_task_res_req_template_id",
                "item_templates",
                ["template_id"],
                ["id"],
                ondelete="CASCADE",
            )
        if "ingredient_key" not in trr_cols:
            batch_op.add_column(
                sa.Column("ingredient_key", sa.String(length=100), nullable=True)
            )
        if "unit" not in trr_cols:
            batch_op.add_column(
                sa.Column("unit", sa.String(length=20), nullable=True)
            )
        batch_op.create_check_constraint(
            "ck_task_res_req_target_present",
            "resource_id IS NOT NULL OR template_id IS NOT NULL OR ingredient_key IS NOT NULL",
        )

    insp = sa.inspect(bind)
    trr_indexes = {idx["name"] for idx in insp.get_indexes("task_resource_requirements")}
    if op.f("ix_task_resource_requirements_template_id") not in trr_indexes:
        op.create_index(
            op.f("ix_task_resource_requirements_template_id"),
            "task_resource_requirements",
            ["template_id"],
            unique=False,
        )

    # 3. procurement_items: optional domain & template_id
    proc_cols = {c["name"] for c in insp.get_columns("procurement_items")}
    with op.batch_alter_table("procurement_items", recreate=recreate_mode) as batch_op:
        if "domain" not in proc_cols:
            batch_op.add_column(sa.Column("domain", sa.String(length=20), nullable=True))
            batch_op.create_check_constraint(
                "ck_procurement_domain",
                "domain IS NULL OR domain IN ('ASSET', 'CONSUMABLE', 'FOOD')",
            )
        if "template_id" not in proc_cols:
            batch_op.add_column(
                sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_procurement_items_template_id",
                "item_templates",
                ["template_id"],
                ["id"],
                ondelete="SET NULL",
            )

    insp = sa.inspect(bind)
    proc_indexes = {idx["name"] for idx in insp.get_indexes("procurement_items")}
    if op.f("ix_procurement_items_template_id") not in proc_indexes:
        op.create_index(
            op.f("ix_procurement_items_template_id"),
            "procurement_items",
            ["template_id"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    # 3. procurement_items downgrade
    proc_cols = {c["name"] for c in insp.get_columns("procurement_items")}
    proc_indexes = {idx["name"] for idx in insp.get_indexes("procurement_items")}
    if op.f("ix_procurement_items_template_id") in proc_indexes:
        op.drop_index(op.f("ix_procurement_items_template_id"), table_name="procurement_items")

    with op.batch_alter_table("procurement_items", recreate=recreate_mode) as batch_op:
        if "domain" in proc_cols:
            try:
                batch_op.drop_constraint("ck_procurement_domain", type_="check")
            except Exception:
                pass
        if "template_id" in proc_cols:
            try:
                batch_op.drop_constraint("fk_procurement_items_template_id", type_="foreignkey")
            except Exception:
                pass
            batch_op.drop_column("template_id")
        if "domain" in proc_cols:
            batch_op.drop_column("domain")

    # 2. task_resource_requirements downgrade
    insp = sa.inspect(bind)
    trr_cols = {c["name"] for c in insp.get_columns("task_resource_requirements")}
    trr_indexes = {idx["name"] for idx in insp.get_indexes("task_resource_requirements")}
    if op.f("ix_task_resource_requirements_template_id") in trr_indexes:
        op.drop_index(
            op.f("ix_task_resource_requirements_template_id"),
            table_name="task_resource_requirements",
        )

    # Remove rows with NULL resource_id before restoring NOT NULL constraint
    op.execute(sa.text("DELETE FROM task_resource_requirements WHERE resource_id IS NULL"))

    with op.batch_alter_table("task_resource_requirements", recreate=recreate_mode) as batch_op:
        try:
            batch_op.drop_constraint("ck_task_res_req_target_present", type_="check")
        except Exception:
            pass
        if "unit" in trr_cols:
            batch_op.drop_column("unit")
        if "ingredient_key" in trr_cols:
            batch_op.drop_column("ingredient_key")
        if "template_id" in trr_cols:
            try:
                batch_op.drop_constraint("fk_task_res_req_template_id", type_="foreignkey")
            except Exception:
                pass
            batch_op.drop_column("template_id")
        batch_op.alter_column(
            "resource_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=False,
        )

    # 1. items downgrade
    insp = sa.inspect(bind)
    item_cols = {c["name"] for c in insp.get_columns("items")}
    item_indexes = {idx["name"] for idx in insp.get_indexes("items")}
    if "idx_items_space_domain" in item_indexes:
        op.drop_index("idx_items_space_domain", table_name="items")
    if op.f("ix_items_template_id") in item_indexes:
        op.drop_index(op.f("ix_items_template_id"), table_name="items")

    with op.batch_alter_table("items", recreate=recreate_mode) as batch_op:
        if "precision_level" in item_cols:
            try:
                batch_op.drop_constraint("ck_items_precision_level", type_="check")
            except Exception:
                pass
            batch_op.drop_column("precision_level")
        if "template_id" in item_cols:
            try:
                batch_op.drop_constraint("fk_items_template_id", type_="foreignkey")
            except Exception:
                pass
            batch_op.drop_column("template_id")
        if "domain" in item_cols:
            try:
                batch_op.drop_constraint("ck_items_domain", type_="check")
            except Exception:
                pass
            batch_op.drop_column("domain")
