"""add task definitions, KCS, recurrence, chaining, instances, and reward ledger

Revision ID: 004_task_system
Revises: 003_data_integrity
Create Date: 2026-11-13 19:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "004_task_system"
down_revision: Union[str, None] = "003_data_integrity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "task_definitions" not in existing_tables:
        op.create_table(
            "task_definitions",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("container_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("category", sa.String(length=100), nullable=True),
            sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("difficulty_weight", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("base_points", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("knowledge_status", sa.String(length=20), nullable=False, server_default="DRAFT"),
            sa.Column("knowledge_content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("default_assignment_mode", sa.String(length=20), nullable=False, server_default="BOUNTY_POOL"),
            sa.Column("default_assignee_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("last_assigned_member_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("estimated_minutes >= 1", name="ck_task_def_est_min"),
            sa.CheckConstraint("difficulty_weight >= 1 AND difficulty_weight <= 5", name="ck_task_def_diff_weight"),
            sa.CheckConstraint("base_points >= 0", name="ck_task_def_base_points"),
            sa.CheckConstraint("knowledge_status IN ('DRAFT', 'VERIFIED')", name="ck_task_def_knowledge_status"),
            sa.CheckConstraint(
                "default_assignment_mode IN ('DIRECT', 'ROUND_ROBIN', 'BOUNTY_POOL')",
                name="ck_task_def_assignment_mode",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["asset_id"], ["items.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["container_id"], ["containers.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["default_assignee_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["last_assigned_member_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_task_definitions_space_id"), "task_definitions", ["space_id"], unique=False)
        op.create_index(op.f("ix_task_definitions_asset_id"), "task_definitions", ["asset_id"], unique=False)
        op.create_index(op.f("ix_task_definitions_container_id"), "task_definitions", ["container_id"], unique=False)

    if "task_resource_requirements" not in existing_tables:
        op.create_table(
            "task_resource_requirements",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("task_def_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("quantity_needed", sa.Numeric(precision=10, scale=2), nullable=False, server_default="1.00"),
            sa.Column("is_consumable", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.CheckConstraint("quantity_needed >= 0", name="ck_task_res_req_qty_non_negative"),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["task_def_id"], ["task_definitions.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["resource_id"], ["items.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_task_resource_requirements_space_id"),
            "task_resource_requirements",
            ["space_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_task_resource_requirements_task_def_id"),
            "task_resource_requirements",
            ["task_def_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_task_resource_requirements_resource_id"),
            "task_resource_requirements",
            ["resource_id"],
            unique=False,
        )
        op.create_index(
            "idx_task_resource_req_space",
            "task_resource_requirements",
            ["space_id", "task_def_id"],
            unique=False,
        )

    if "recurrence_rules" not in existing_tables:
        op.create_table(
            "recurrence_rules",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("task_def_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("mode", sa.String(length=20), nullable=False, server_default="FLOATING"),
            sa.Column("rrule_string", sa.String(length=255), nullable=True),
            sa.Column("interval_days", sa.Integer(), nullable=True),
            sa.Column("trigger_condition", sa.String(length=255), nullable=True),
            sa.Column("grace_period_days", sa.Integer(), nullable=False, server_default="2"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.CheckConstraint("mode IN ('FIXED', 'FLOATING', 'TRIGGER')", name="ck_recurrence_mode"),
            sa.CheckConstraint("interval_days IS NULL OR interval_days >= 1", name="ck_recurrence_interval_days"),
            sa.CheckConstraint("grace_period_days >= 0", name="ck_recurrence_grace_period"),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["task_def_id"], ["task_definitions.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("task_def_id"),
        )
        op.create_index(op.f("ix_recurrence_rules_space_id"), "recurrence_rules", ["space_id"], unique=False)

    if "task_follow_up_rules" not in existing_tables:
        op.create_table(
            "task_follow_up_rules",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("source_task_def_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("target_task_def_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("trigger_status", sa.String(length=20), nullable=False, server_default="DONE"),
            sa.Column("delay_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("due_window_minutes", sa.Integer(), nullable=True),
            sa.Column("assignment_mode", sa.String(length=30), nullable=False, server_default="USE_TARGET_DEFAULT"),
            sa.Column("is_optional", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("source_task_def_id <> target_task_def_id", name="no_self_followup"),
            sa.CheckConstraint("delay_minutes >= 0", name="ck_followup_delay_non_negative"),
            sa.CheckConstraint("due_window_minutes IS NULL OR due_window_minutes >= 1", name="ck_followup_due_window_pos"),
            sa.CheckConstraint(
                "assignment_mode IN ('INHERIT_PREVIOUS', 'BOUNTY_POOL', 'USE_TARGET_DEFAULT')",
                name="ck_followup_assignment_mode",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["source_task_def_id"], ["task_definitions.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["target_task_def_id"], ["task_definitions.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_task_follow_up_rules_space_id"), "task_follow_up_rules", ["space_id"], unique=False)
        op.create_index("idx_followup_source", "task_follow_up_rules", ["space_id", "source_task_def_id"], unique=False)

    if "task_instances" not in existing_tables:
        op.create_table(
            "task_instances",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("task_def_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("assigned_to", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="OPEN"),
            sa.Column("parent_instance_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("chain_root_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("actual_minutes", sa.Integer(), nullable=True),
            sa.Column("completion_notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "status IN ('SCHEDULED', 'OPEN', 'IN_PROGRESS', 'SNOOZED', 'DONE', 'SKIPPED')",
                name="ck_task_instance_status",
            ),
            sa.CheckConstraint("actual_minutes IS NULL OR actual_minutes >= 1", name="ck_task_instance_actual_min"),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["task_def_id"], ["task_definitions.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["assigned_to"], ["users.id"]),
            sa.ForeignKeyConstraint(["parent_instance_id"], ["task_instances.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["chain_root_id"], ["task_instances.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_task_instances_space_id"), "task_instances", ["space_id"], unique=False)
        op.create_index(op.f("ix_task_instances_task_def_id"), "task_instances", ["task_def_id"], unique=False)
        op.create_index(op.f("ix_task_instances_assigned_to"), "task_instances", ["assigned_to"], unique=False)
        op.create_index(
            "idx_task_instances_status_avail",
            "task_instances",
            ["space_id", "status", "available_at"],
            unique=False,
        )
        op.create_index("idx_task_instances_chain_root", "task_instances", ["chain_root_id"], unique=False)

    if "reward_ledger" not in existing_tables:
        op.create_table(
            "reward_ledger",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("instance_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("points_delta", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(length=255), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["member_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["instance_id"], ["task_instances.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_reward_ledger_space_id"), "reward_ledger", ["space_id"], unique=False)
        op.create_index("idx_reward_ledger_member", "reward_ledger", ["space_id", "member_id", "created_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    for table_name in (
        "reward_ledger",
        "task_instances",
        "task_follow_up_rules",
        "recurrence_rules",
        "task_resource_requirements",
        "task_definitions",
    ):
        if table_name in existing_tables:
            op.drop_table(table_name)
