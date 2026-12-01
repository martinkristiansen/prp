"""add shopping_trips and procurement_items tables for EPIC 3 procurement & restock

Revision ID: 005_procurement_restock
Revises: 004_task_system
Create Date: 2026-11-30 22:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "005_procurement_restock"
down_revision: Union[str, None] = "004_task_system"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "shopping_trips" not in existing_tables:
        op.create_table(
            "shopping_trips",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("store_name", sa.String(length=120), nullable=True),
            sa.Column("total_actual_price", sa.Numeric(precision=12, scale=2), nullable=True),
            sa.Column("currency", sa.String(length=3), nullable=False, server_default="NOK"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("completed_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "total_actual_price IS NULL OR total_actual_price >= 0",
                name="ck_shopping_trip_total_non_negative",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["completed_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_shopping_trips_space_id"), "shopping_trips", ["space_id"], unique=False)
        op.create_index(
            "idx_shopping_trips_space_completed",
            "shopping_trips",
            ["space_id", "completed_at"],
            unique=False,
        )

    if "procurement_items" not in existing_tables:
        op.create_table(
            "procurement_items",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("title", sa.String(length=150), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PLANNED"),
            sa.Column("source", sa.String(length=30), nullable=False, server_default="MANUAL"),
            sa.Column("quantity", sa.Numeric(precision=10, scale=2), nullable=False, server_default="1.00"),
            sa.Column("unit", sa.String(length=20), nullable=False, server_default="pcs"),
            sa.Column("category", sa.String(length=80), nullable=True),
            sa.Column("linked_item_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("preferred_container_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("source_task_instance_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("trip_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("estimated_price", sa.Numeric(precision=12, scale=2), nullable=True),
            sa.Column("actual_price", sa.Numeric(precision=12, scale=2), nullable=True),
            sa.Column("currency", sa.String(length=3), nullable=False, server_default="NOK"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("quantity >= 0", name="ck_procurement_quantity_non_negative"),
            sa.CheckConstraint(
                "estimated_price IS NULL OR estimated_price >= 0",
                name="ck_procurement_est_price_non_negative",
            ),
            sa.CheckConstraint(
                "actual_price IS NULL OR actual_price >= 0",
                name="ck_procurement_act_price_non_negative",
            ),
            sa.CheckConstraint(
                "status IN ('SUGGESTED', 'PLANNED', 'IN_CART', 'PURCHASED', 'RECEIVED', 'CANCELLED')",
                name="ck_procurement_status",
            ),
            sa.CheckConstraint(
                "source IN ('MANUAL', 'TASK_RESTOCK', 'LOW_STOCK', 'MEAL_PLAN')",
                name="ck_procurement_source",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["linked_item_id"], ["items.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["preferred_container_id"], ["containers.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["source_task_instance_id"], ["task_instances.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["trip_id"], ["shopping_trips.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_procurement_items_space_id"), "procurement_items", ["space_id"], unique=False)
        op.create_index(
            op.f("ix_procurement_items_linked_item_id"),
            "procurement_items",
            ["linked_item_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_procurement_items_preferred_container_id"),
            "procurement_items",
            ["preferred_container_id"],
            unique=False,
        )
        op.create_index(op.f("ix_procurement_items_trip_id"), "procurement_items", ["trip_id"], unique=False)
        op.create_index(
            "idx_procurement_space_status",
            "procurement_items",
            ["space_id", "status", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    for table_name in ("procurement_items", "shopping_trips"):
        if table_name in existing_tables:
            op.drop_table(table_name)
