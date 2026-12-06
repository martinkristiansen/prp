"""add user_accounts, space_memberships, member_profiles and profile FK columns (People Foundations Inc 1)

Revision ID: 011_identity_and_people_foundations
Revises: 010_space_modules
Create Date: 2026-12-06 10:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "011_identity_and_people_foundations"
down_revision: Union[str, None] = "010_space_modules"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    # 1. roles: add UNIQUE (space_id, id) for composite Space-scoped FKs
    role_uqs = {uq["name"] for uq in insp.get_unique_constraints("roles")}
    if "uq_roles_space_id_id" not in role_uqs:
        with op.batch_alter_table("roles", recreate=recreate_mode) as batch_op:
            batch_op.create_unique_constraint("uq_roles_space_id_id", ["space_id", "id"])

    # 2. user_accounts (instance-level authentication identity)
    if "user_accounts" not in existing_tables:
        op.create_table(
            "user_accounts",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("identity_provider", sa.String(length=100), nullable=False),
            sa.Column("subject_id", sa.String(length=255), nullable=True),
            sa.Column("email", sa.String(length=255), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint(
                "status IN ('ACTIVE', 'SUSPENDED', 'ERASED')",
                name="ck_user_accounts_status",
            ),
            sa.CheckConstraint(
                "(status = 'ERASED' AND subject_id IS NULL) OR (status != 'ERASED' AND subject_id IS NOT NULL)",
                name="ck_user_accounts_status_subject",
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "uq_user_accounts_provider_subject",
            "user_accounts",
            ["identity_provider", "subject_id"],
            unique=True,
            postgresql_where=sa.text("subject_id IS NOT NULL"),
            sqlite_where=sa.text("subject_id IS NOT NULL"),
        )

    # 3. space_memberships (Space-scoped access & RBAC authorization; preserves users.id 1:1)
    if "space_memberships" not in existing_tables:
        op.create_table(
            "space_memberships",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("user_account_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint(
                "status IN ('ACTIVE', 'REVOKED')",
                name="ck_space_memberships_status",
            ),
            sa.CheckConstraint(
                "(status != 'ACTIVE') OR (user_account_id IS NOT NULL)",
                name="ck_space_memberships_active_has_account",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["user_account_id"], ["user_accounts.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(
                ["space_id", "role_id"],
                ["roles.space_id", "roles.id"],
                name="fk_space_memberships_space_role",
                ondelete="RESTRICT",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("space_id", "id", name="uq_space_memberships_space_id_id"),
        )
        op.create_index(op.f("ix_space_memberships_space_id"), "space_memberships", ["space_id"], unique=False)
        op.create_index(
            op.f("ix_space_memberships_user_account_id"),
            "space_memberships",
            ["user_account_id"],
            unique=False,
        )
        op.create_index(
            "uq_space_memberships_space_account",
            "space_memberships",
            ["space_id", "user_account_id"],
            unique=True,
            postgresql_where=sa.text("user_account_id IS NOT NULL"),
            sqlite_where=sa.text("user_account_id IS NOT NULL"),
        )

    # 4. member_profiles (Space-local human participant, independent of login capability)
    if "member_profiles" not in existing_tables:
        op.create_table(
            "member_profiles",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("display_name", sa.String(length=100), nullable=True),
            sa.Column("profile_kind", sa.String(length=20), nullable=False, server_default="RESIDENT"),
            sa.Column("household_role", sa.String(length=30), nullable=True),
            sa.Column("eligible_for_rotation", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("erased_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint(
                "profile_kind IN ('RESIDENT', 'GUEST')",
                name="ck_member_profiles_kind",
            ),
            sa.CheckConstraint(
                "status IN ('ACTIVE', 'ARCHIVED', 'EXPIRED', 'ERASED')",
                name="ck_member_profiles_status",
            ),
            sa.CheckConstraint(
                "(status = 'ERASED' AND display_name IS NULL) OR (status != 'ERASED' AND display_name IS NOT NULL)",
                name="ck_member_profiles_erased_name",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(
                ["space_id", "membership_id"],
                ["space_memberships.space_id", "space_memberships.id"],
                name="fk_member_profiles_space_membership",
                ondelete="RESTRICT",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("space_id", "id", name="uq_member_profiles_space_id_id"),
        )
        op.create_index(op.f("ix_member_profiles_space_id"), "member_profiles", ["space_id"], unique=False)
        op.create_index(
            "uq_member_profiles_space_membership",
            "member_profiles",
            ["space_id", "membership_id"],
            unique=True,
            postgresql_where=sa.text("membership_id IS NOT NULL"),
            sqlite_where=sa.text("membership_id IS NOT NULL"),
        )
        op.create_index(
            "idx_member_profiles_space_status",
            "member_profiles",
            ["space_id", "status"],
            unique=False,
        )

    # 5. Expand task_definitions with nullable profile FKs
    insp = sa.inspect(bind)
    td_cols = {c["name"] for c in insp.get_columns("task_definitions")}
    if "default_assignee_profile_id" not in td_cols or "last_assigned_profile_id" not in td_cols:
        with op.batch_alter_table("task_definitions", recreate=recreate_mode) as batch_op:
            if "default_assignee_profile_id" not in td_cols:
                batch_op.add_column(
                    sa.Column("default_assignee_profile_id", postgresql.UUID(as_uuid=True), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_task_def_default_assignee_profile",
                    "member_profiles",
                    ["space_id", "default_assignee_profile_id"],
                    ["space_id", "id"],
                    ondelete="RESTRICT",
                )
            if "last_assigned_profile_id" not in td_cols:
                batch_op.add_column(
                    sa.Column("last_assigned_profile_id", postgresql.UUID(as_uuid=True), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_task_def_last_assigned_profile",
                    "member_profiles",
                    ["space_id", "last_assigned_profile_id"],
                    ["space_id", "id"],
                    ondelete="RESTRICT",
                )

    # 6. Expand task_instances with nullable assigned_profile_id
    insp = sa.inspect(bind)
    ti_cols = {c["name"] for c in insp.get_columns("task_instances")}
    if "assigned_profile_id" not in ti_cols:
        with op.batch_alter_table("task_instances", recreate=recreate_mode) as batch_op:
            batch_op.add_column(
                sa.Column("assigned_profile_id", postgresql.UUID(as_uuid=True), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_task_inst_assigned_profile",
                "member_profiles",
                ["space_id", "assigned_profile_id"],
                ["space_id", "id"],
                ondelete="RESTRICT",
            )
        op.create_index(
            op.f("ix_task_instances_assigned_profile_id"),
            "task_instances",
            ["assigned_profile_id"],
            unique=False,
        )

    # 7. Expand reward_ledger with nullable member_profile_id and reason_code (OD-10, OD-17)
    insp = sa.inspect(bind)
    rl_cols = {c["name"] for c in insp.get_columns("reward_ledger")}
    if "member_profile_id" not in rl_cols or "reason_code" not in rl_cols:
        with op.batch_alter_table("reward_ledger", recreate=recreate_mode) as batch_op:
            if "member_profile_id" not in rl_cols:
                batch_op.add_column(
                    sa.Column("member_profile_id", postgresql.UUID(as_uuid=True), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_reward_ledger_member_profile",
                    "member_profiles",
                    ["space_id", "member_profile_id"],
                    ["space_id", "id"],
                    ondelete="RESTRICT",
                )
            if "reason_code" not in rl_cols:
                batch_op.add_column(
                    sa.Column("reason_code", sa.String(length=40), nullable=True)
                )
                batch_op.create_check_constraint(
                    "ck_reward_ledger_reason_code",
                    "reason_code IS NULL OR reason_code IN ('TASK_COMPLETED', 'QUEST_CLAIMED', 'REWARD_REDEEMED', 'MANUAL_ADJUSTMENT')",
                )
        insp = sa.inspect(bind)
        rl_indexes = {idx["name"] for idx in insp.get_indexes("reward_ledger")}
        if op.f("ix_reward_ledger_member_profile_id") not in rl_indexes:
            op.create_index(
                op.f("ix_reward_ledger_member_profile_id"),
                "reward_ledger",
                ["member_profile_id"],
                unique=False,
            )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    # Reverse 7: reward_ledger
    if "reward_ledger" in existing_tables:
        rl_cols = {c["name"] for c in insp.get_columns("reward_ledger")}
        rl_indexes = {idx["name"] for idx in insp.get_indexes("reward_ledger")}
        if op.f("ix_reward_ledger_member_profile_id") in rl_indexes:
            op.drop_index(op.f("ix_reward_ledger_member_profile_id"), table_name="reward_ledger")
        if "member_profile_id" in rl_cols or "reason_code" in rl_cols:
            with op.batch_alter_table("reward_ledger", recreate=recreate_mode) as batch_op:
                if "reason_code" in rl_cols:
                    batch_op.drop_constraint("ck_reward_ledger_reason_code", type_="check")
                    batch_op.drop_column("reason_code")
                if "member_profile_id" in rl_cols:
                    batch_op.drop_constraint("fk_reward_ledger_member_profile", type_="foreignkey")
                    batch_op.drop_column("member_profile_id")

    # Reverse 6: task_instances
    insp = sa.inspect(bind)
    if "task_instances" in existing_tables:
        ti_cols = {c["name"] for c in insp.get_columns("task_instances")}
        ti_indexes = {idx["name"] for idx in insp.get_indexes("task_instances")}
        if op.f("ix_task_instances_assigned_profile_id") in ti_indexes:
            op.drop_index(op.f("ix_task_instances_assigned_profile_id"), table_name="task_instances")
        if "assigned_profile_id" in ti_cols:
            with op.batch_alter_table("task_instances", recreate=recreate_mode) as batch_op:
                batch_op.drop_constraint("fk_task_inst_assigned_profile", type_="foreignkey")
                batch_op.drop_column("assigned_profile_id")

    # Reverse 5: task_definitions
    insp = sa.inspect(bind)
    if "task_definitions" in existing_tables:
        td_cols = {c["name"] for c in insp.get_columns("task_definitions")}
        if "default_assignee_profile_id" in td_cols or "last_assigned_profile_id" in td_cols:
            with op.batch_alter_table("task_definitions", recreate=recreate_mode) as batch_op:
                if "last_assigned_profile_id" in td_cols:
                    batch_op.drop_constraint("fk_task_def_last_assigned_profile", type_="foreignkey")
                    batch_op.drop_column("last_assigned_profile_id")
                if "default_assignee_profile_id" in td_cols:
                    batch_op.drop_constraint("fk_task_def_default_assignee_profile", type_="foreignkey")
                    batch_op.drop_column("default_assignee_profile_id")

    # Reverse 4: member_profiles
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())
    if "member_profiles" in existing_tables:
        op.drop_index("idx_member_profiles_space_status", table_name="member_profiles")
        op.drop_index("uq_member_profiles_space_membership", table_name="member_profiles")
        op.drop_index(op.f("ix_member_profiles_space_id"), table_name="member_profiles")
        op.drop_table("member_profiles")

    # Reverse 3: space_memberships
    if "space_memberships" in existing_tables:
        op.drop_index("uq_space_memberships_space_account", table_name="space_memberships")
        op.drop_index(op.f("ix_space_memberships_user_account_id"), table_name="space_memberships")
        op.drop_index(op.f("ix_space_memberships_space_id"), table_name="space_memberships")
        op.drop_table("space_memberships")

    # Reverse 2: user_accounts
    if "user_accounts" in existing_tables:
        op.drop_index("uq_user_accounts_provider_subject", table_name="user_accounts")
        op.drop_table("user_accounts")

    # Reverse 1: roles unique constraint
    insp = sa.inspect(bind)
    if "roles" in set(insp.get_table_names()):
        role_uqs = {uq["name"] for uq in insp.get_unique_constraints("roles")}
        if "uq_roles_space_id_id" in role_uqs:
            with op.batch_alter_table("roles", recreate=recreate_mode) as batch_op:
                batch_op.drop_constraint("uq_roles_space_id_id", type_="unique")
