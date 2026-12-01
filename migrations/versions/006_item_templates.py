"""add item_templates table for PRP-CAP-021 reusable blueprints

Revision ID: 006_item_templates
Revises: 005_procurement_restock
Create Date: 2026-11-30 23:01:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "006_item_templates"
down_revision: Union[str, None] = "005_procurement_restock"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "item_templates" not in existing_tables:
        op.create_table(
            "item_templates",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("name", sa.String(length=150), nullable=False),
            sa.Column("domain", sa.String(length=20), nullable=False, server_default="ASSET"),
            sa.Column("category", sa.String(length=80), nullable=True),
            sa.Column("default_quantity", sa.Numeric(precision=10, scale=2), nullable=False, server_default="1.00"),
            sa.Column("default_unit", sa.String(length=20), nullable=False, server_default="pcs"),
            sa.Column("default_tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("default_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("preferred_container_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("default_quantity >= 0", name="ck_item_template_qty_non_negative"),
            sa.CheckConstraint(
                "domain IN ('ASSET', 'CONSUMABLE', 'FOOD')",
                name="ck_item_template_domain",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["preferred_container_id"], ["containers.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("space_id", "name", name="uq_space_item_template_name"),
        )
        op.create_index(op.f("ix_item_templates_space_id"), "item_templates", ["space_id"], unique=False)
        op.create_index(
            op.f("ix_item_templates_preferred_container_id"),
            "item_templates",
            ["preferred_container_id"],
            unique=False,
        )
        op.create_index(
            "idx_item_templates_space_domain",
            "item_templates",
            ["space_id", "domain"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "item_templates" in existing_tables:
        op.drop_table("item_templates")
