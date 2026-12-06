"""repoint actor/creator FKs to space_memberships, drop deprecated task/reward columns and legacy users table (PPL-061)

Revision ID: 015_drop_legacy_users
Revises: 014_ledger_triggers_relink
Create Date: 2026-12-06 12:20:00.000000

"""
import os
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "015_drop_legacy_users"
down_revision: Union[str, None] = "014_ledger_triggers_relink"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQLITE_NAMING_CONVENTION = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}

SIMPLE_ACTOR_FKS = [
    ("recipes", "created_by", "fk_recipes_created_by_membership", "RESTRICT"),
    ("meal_plan_entries", "created_by", "fk_meal_plan_created_by_membership", "RESTRICT"),
    ("item_templates", "created_by", "fk_item_templates_created_by_membership", "RESTRICT"),
    ("media_attachments", "uploaded_by", "fk_media_uploaded_by_membership", "SET NULL"),
    ("shopping_trips", "completed_by", "fk_shopping_trips_completed_by_membership", "RESTRICT"),
    ("procurement_items", "created_by", "fk_procurement_items_created_by_membership", "RESTRICT"),
]


def _drop_reward_ledger_triggers(dialect_name: str) -> None:
    if dialect_name == "postgresql":
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_truncate ON reward_ledger;"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_update_delete ON reward_ledger;"))
    elif dialect_name == "sqlite":
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_delete;"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_update;"))


def _install_reward_ledger_triggers(dialect_name: str) -> None:
    if dialect_name == "postgresql":
        op.execute(
            sa.text(
                """
                CREATE OR REPLACE FUNCTION prevent_reward_ledger_modification()
                RETURNS TRIGGER AS $$
                BEGIN
                    RAISE EXCEPTION 'PRP Invariant Violation: RewardLedger is append-only. UPDATE and DELETE are strictly forbidden.';
                END;
                $$ LANGUAGE plpgsql;
                """
            )
        )
        op.execute(
            sa.text(
                """
                DROP TRIGGER IF EXISTS prevent_reward_ledger_update_delete ON reward_ledger;
                CREATE TRIGGER prevent_reward_ledger_update_delete
                BEFORE UPDATE OR DELETE ON reward_ledger
                FOR EACH ROW EXECUTE FUNCTION prevent_reward_ledger_modification();
                """
            )
        )
        op.execute(
            sa.text(
                """
                DROP TRIGGER IF EXISTS prevent_reward_ledger_truncate ON reward_ledger;
                CREATE TRIGGER prevent_reward_ledger_truncate
                BEFORE TRUNCATE ON reward_ledger
                FOR EACH STATEMENT EXECUTE FUNCTION prevent_reward_ledger_modification();
                """
            )
        )
    elif dialect_name == "sqlite":
        op.execute(
            sa.text(
                """
                CREATE TRIGGER IF NOT EXISTS prevent_reward_ledger_update
                BEFORE UPDATE ON reward_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'PRP Invariant Violation: RewardLedger is append-only. UPDATE and DELETE are strictly forbidden.');
                END;
                """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE TRIGGER IF NOT EXISTS prevent_reward_ledger_delete
                BEFORE DELETE ON reward_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'PRP Invariant Violation: RewardLedger is append-only. UPDATE and DELETE are strictly forbidden.');
                END;
                """
            )
        )


def _install_sqlite_event_triggers() -> None:
    op.execute(
        sa.text(
            """
            CREATE TRIGGER IF NOT EXISTS prevent_event_update
            BEFORE UPDATE ON events
            BEGIN
                SELECT RAISE(ABORT, 'PRP Invariant Violation: Events are append-only. UPDATE and DELETE are strictly forbidden.');
            END;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER IF NOT EXISTS prevent_event_delete
            BEFORE DELETE ON events
            BEGIN
                SELECT RAISE(ABORT, 'PRP Invariant Violation: Events are append-only. UPDATE and DELETE are strictly forbidden.');
            END;
            """
        )
    )


def _fk_names_to_table(bind, table_name: str, referred_table: str, col_name: str | None = None) -> list[str]:
    insp = sa.inspect(bind)
    names: list[str] = []
    for fk in insp.get_foreign_keys(table_name):
        if fk.get("referred_table") != referred_table:
            continue
        cols = fk.get("constrained_columns") or []
        if col_name is not None and col_name not in cols:
            continue
        if fk.get("name"):
            names.append(fk["name"])
    return names


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    is_sqlite = dialect == "sqlite"
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    # 1. Safety-net idempotent backfill before dropping legacy columns/table
    _drop_reward_ledger_triggers(dialect)

    if "task_definitions" in existing_tables:
        td_cols = {c["name"] for c in insp.get_columns("task_definitions")}
        if "default_assignee_id" in td_cols:
            bind.execute(
                sa.text(
                    """
                    UPDATE task_definitions
                    SET default_assignee_profile_id = (
                        SELECT mp.id FROM member_profiles mp
                        WHERE mp.space_id = task_definitions.space_id
                          AND mp.membership_id = task_definitions.default_assignee_id
                        LIMIT 1
                    )
                    WHERE default_assignee_profile_id IS NULL
                      AND default_assignee_id IS NOT NULL
                    """
                )
            )
        if "last_assigned_member_id" in td_cols:
            bind.execute(
                sa.text(
                    """
                    UPDATE task_definitions
                    SET last_assigned_profile_id = (
                        SELECT mp.id FROM member_profiles mp
                        WHERE mp.space_id = task_definitions.space_id
                          AND mp.membership_id = task_definitions.last_assigned_member_id
                        LIMIT 1
                    )
                    WHERE last_assigned_profile_id IS NULL
                      AND last_assigned_member_id IS NOT NULL
                    """
                )
            )

    if "task_instances" in existing_tables:
        ti_cols = {c["name"] for c in insp.get_columns("task_instances")}
        if "assigned_to" in ti_cols:
            bind.execute(
                sa.text(
                    """
                    UPDATE task_instances
                    SET assigned_profile_id = (
                        SELECT mp.id FROM member_profiles mp
                        WHERE mp.space_id = task_instances.space_id
                          AND mp.membership_id = task_instances.assigned_to
                        LIMIT 1
                    )
                    WHERE assigned_profile_id IS NULL
                      AND assigned_to IS NOT NULL
                    """
                )
            )

    if "reward_ledger" in existing_tables:
        rl_cols = {c["name"] for c in insp.get_columns("reward_ledger")}
        if "member_id" in rl_cols:
            bind.execute(
                sa.text(
                    """
                    UPDATE reward_ledger
                    SET member_profile_id = (
                        SELECT mp.id FROM member_profiles mp
                        WHERE mp.space_id = reward_ledger.space_id
                          AND mp.membership_id = reward_ledger.member_id
                        LIMIT 1
                    )
                    WHERE member_profile_id IS NULL
                      AND member_id IS NOT NULL
                    """
                )
            )

    # 2. Repoint events.actor_id -> composite Space-scoped FK on space_memberships(space_id, id)
    if is_sqlite:
        with op.batch_alter_table(
            "events",
            recreate="always",
            naming_convention=SQLITE_NAMING_CONVENTION,
        ) as batch_op:
            batch_op.drop_constraint("fk_events_actor_id_users", type_="foreignkey")
            batch_op.create_foreign_key(
                "fk_events_space_actor",
                "space_memberships",
                ["space_id", "actor_id"],
                ["space_id", "id"],
                ondelete="RESTRICT",
            )
        _install_sqlite_event_triggers()
    else:
        for fk_name in _fk_names_to_table(bind, "events", "users", "actor_id"):
            op.drop_constraint(fk_name, "events", type_="foreignkey")
        op.create_foreign_key(
            "fk_events_space_actor",
            "events",
            "space_memberships",
            ["space_id", "actor_id"],
            ["space_id", "id"],
            ondelete="RESTRICT",
        )

    # 3. Repoint remaining 6 creator/actor FKs to space_memberships.id
    for tbl, col, fk_name, ondelete in SIMPLE_ACTOR_FKS:
        if is_sqlite:
            with op.batch_alter_table(
                tbl,
                recreate="always",
                naming_convention=SQLITE_NAMING_CONVENTION,
            ) as batch_op:
                batch_op.drop_constraint(f"fk_{tbl}_{col}_users", type_="foreignkey")
                batch_op.create_foreign_key(
                    fk_name,
                    "space_memberships",
                    [col],
                    ["id"],
                    ondelete=ondelete,
                )
        else:
            for old_fk in _fk_names_to_table(bind, tbl, "users", col):
                op.drop_constraint(old_fk, tbl, type_="foreignkey")
            op.create_foreign_key(
                fk_name,
                tbl,
                "space_memberships",
                [col],
                ["id"],
                ondelete=ondelete,
            )

    # 4. Drop deprecated legacy columns on task_definitions, task_instances, and reward_ledger
    insp = sa.inspect(bind)
    td_cols = {c["name"] for c in insp.get_columns("task_definitions")}
    if "default_assignee_id" in td_cols or "last_assigned_member_id" in td_cols:
        if is_sqlite:
            with op.batch_alter_table(
                "task_definitions",
                recreate="always",
                naming_convention=SQLITE_NAMING_CONVENTION,
            ) as batch_op:
                if "default_assignee_id" in td_cols:
                    batch_op.drop_constraint("fk_task_definitions_default_assignee_id_users", type_="foreignkey")
                    batch_op.drop_column("default_assignee_id")
                if "last_assigned_member_id" in td_cols:
                    batch_op.drop_constraint("fk_task_definitions_last_assigned_member_id_users", type_="foreignkey")
                    batch_op.drop_column("last_assigned_member_id")
        else:
            for old_fk in _fk_names_to_table(bind, "task_definitions", "users"):
                op.drop_constraint(old_fk, "task_definitions", type_="foreignkey")
            if "default_assignee_id" in td_cols:
                op.drop_column("task_definitions", "default_assignee_id")
            if "last_assigned_member_id" in td_cols:
                op.drop_column("task_definitions", "last_assigned_member_id")

    insp = sa.inspect(bind)
    ti_cols = {c["name"] for c in insp.get_columns("task_instances")}
    ti_indexes = {idx["name"] for idx in insp.get_indexes("task_instances")}
    if "assigned_to" in ti_cols:
        if is_sqlite:
            with op.batch_alter_table(
                "task_instances",
                recreate="always",
                naming_convention=SQLITE_NAMING_CONVENTION,
            ) as batch_op:
                if "ix_task_instances_assigned_to" in ti_indexes:
                    batch_op.drop_index("ix_task_instances_assigned_to")
                batch_op.drop_constraint("fk_task_instances_assigned_to_users", type_="foreignkey")
                batch_op.drop_column("assigned_to")
        else:
            if "ix_task_instances_assigned_to" in ti_indexes:
                op.drop_index("ix_task_instances_assigned_to", table_name="task_instances")
            for old_fk in _fk_names_to_table(bind, "task_instances", "users", "assigned_to"):
                op.drop_constraint(old_fk, "task_instances", type_="foreignkey")
            op.drop_column("task_instances", "assigned_to")

    insp = sa.inspect(bind)
    rl_cols = {c["name"] for c in insp.get_columns("reward_ledger")}
    rl_indexes = {idx["name"] for idx in insp.get_indexes("reward_ledger")}
    rl_checks = {ck["name"] for ck in insp.get_check_constraints("reward_ledger")}
    if is_sqlite:
        with op.batch_alter_table(
            "reward_ledger",
            recreate="always",
            naming_convention=SQLITE_NAMING_CONVENTION,
        ) as batch_op:
            if "idx_reward_ledger_member" in rl_indexes:
                batch_op.drop_index("idx_reward_ledger_member")
            if "ck_reward_ledger_target_present" in rl_checks:
                batch_op.drop_constraint("ck_reward_ledger_target_present", type_="check")
            if "member_id" in rl_cols:
                batch_op.drop_constraint("fk_reward_ledger_member_id_users", type_="foreignkey")
                batch_op.drop_column("member_id")
            batch_op.alter_column(
                "member_profile_id",
                existing_type=postgresql.UUID(as_uuid=True),
                nullable=False,
            )
    else:
        if "idx_reward_ledger_member" in rl_indexes:
            op.drop_index("idx_reward_ledger_member", table_name="reward_ledger")
        if "ck_reward_ledger_target_present" in rl_checks:
            op.drop_constraint("ck_reward_ledger_target_present", "reward_ledger", type_="check")
        for old_fk in _fk_names_to_table(bind, "reward_ledger", "users", "member_id"):
            op.drop_constraint(old_fk, "reward_ledger", type_="foreignkey")
        if "member_id" in rl_cols:
            op.drop_column("reward_ledger", "member_id")
        op.alter_column(
            "reward_ledger",
            "member_profile_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=False,
        )

    _install_reward_ledger_triggers(dialect)

    # 5. Drop legacy users table
    insp = sa.inspect(bind)
    if "users" in set(insp.get_table_names()):
        op.drop_table("users")


def downgrade() -> None:
    bind = op.get_bind()
    if os.getenv("PRP_ALLOW_UNSAFE_DOWNGRADE") != "1":
        non_active_accounts = bind.execute(
            sa.text("SELECT COUNT(*) FROM user_accounts WHERE status <> 'ACTIVE'")
        ).scalar_one()
        revoked_memberships = bind.execute(
            sa.text("SELECT COUNT(*) FROM space_memberships WHERE status <> 'ACTIVE' AND user_account_id IS NOT NULL")
        ).scalar_one()
        provider_count = bind.execute(
            sa.text("SELECT COUNT(DISTINCT identity_provider) FROM user_accounts")
        ).scalar_one()
        passive_rewards = bind.execute(
            sa.text(
                """
                SELECT COUNT(*)
                FROM reward_ledger rl
                LEFT JOIN member_profiles mp ON mp.id = rl.member_profile_id
                WHERE mp.membership_id IS NULL
                """
            )
        ).scalar_one()
        if non_active_accounts > 0 or revoked_memberships > 0 or provider_count > 1 or passive_rewards > 0:
            raise RuntimeError(
                "Refusing lossy downgrade of 015_drop_legacy_users: database contains "
                f"non_active_accounts={non_active_accounts}, revoked_memberships={revoked_memberships}, "
                f"identity_providers={provider_count}, passive_rewards={passive_rewards}. "
                "Restore from a pre-upgrade backup instead, or set PRP_ALLOW_UNSAFE_DOWNGRADE=1 to override."
            )
    dialect = bind.dialect.name
    is_sqlite = dialect == "sqlite"
    insp = sa.inspect(bind)

    # 1. Recreate legacy users table and repopulate from space_memberships + user_accounts
    if "users" not in set(insp.get_table_names()):
        op.create_table(
            "users",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("subject_id", sa.String(length=255), nullable=True),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("space_id", "subject_id", name="uq_space_user_subject"),
        )
        op.create_index("ix_users_subject_id", "users", ["subject_id"], unique=False)

    bind.execute(
        sa.text(
            """
            INSERT INTO users (id, space_id, role_id, subject_id, email)
            SELECT
                sm.id,
                sm.space_id,
                sm.role_id,
                ua.subject_id,
                COALESCE(ua.email, CAST(sm.id AS VARCHAR) || '@prp.local')
            FROM space_memberships sm
            LEFT JOIN user_accounts ua ON ua.id = sm.user_account_id
            """
        )
    )

    # 2. Restore reward_ledger.member_id and nullable member_profile_id
    _drop_reward_ledger_triggers(dialect)
    if is_sqlite:
        with op.batch_alter_table("reward_ledger", recreate="always") as batch_op:
            batch_op.add_column(sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=True))
            batch_op.create_foreign_key("fk_reward_ledger_member_id_users", "users", ["member_id"], ["id"])
            batch_op.alter_column(
                "member_profile_id",
                existing_type=postgresql.UUID(as_uuid=True),
                nullable=True,
            )
            batch_op.create_check_constraint(
                "ck_reward_ledger_target_present",
                "member_id IS NOT NULL OR member_profile_id IS NOT NULL",
            )
            batch_op.create_index("idx_reward_ledger_member", ["space_id", "member_id", "created_at"], unique=False)
    else:
        op.add_column("reward_ledger", sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key("fk_reward_ledger_member_id_users", "reward_ledger", "users", ["member_id"], ["id"])
        op.alter_column(
            "reward_ledger",
            "member_profile_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=True,
        )
        op.create_check_constraint(
            "ck_reward_ledger_target_present",
            "reward_ledger",
            "member_id IS NOT NULL OR member_profile_id IS NOT NULL",
        )
        op.create_index("idx_reward_ledger_member", "reward_ledger", ["space_id", "member_id", "created_at"], unique=False)

    bind.execute(
        sa.text(
            """
            UPDATE reward_ledger
            SET member_id = (
                SELECT mp.membership_id FROM member_profiles mp
                WHERE mp.id = reward_ledger.member_profile_id
                LIMIT 1
            )
            WHERE member_id IS NULL
            """
        )
    )
    _install_reward_ledger_triggers(dialect)

    # 3. Restore task_instances.assigned_to and task_definitions legacy columns
    if is_sqlite:
        with op.batch_alter_table("task_instances", recreate="always") as batch_op:
            batch_op.add_column(sa.Column("assigned_to", postgresql.UUID(as_uuid=True), nullable=True))
            batch_op.create_foreign_key("fk_task_instances_assigned_to_users", "users", ["assigned_to"], ["id"])
            batch_op.create_index("ix_task_instances_assigned_to", ["assigned_to"], unique=False)
        with op.batch_alter_table("task_definitions", recreate="always") as batch_op:
            batch_op.add_column(sa.Column("default_assignee_id", postgresql.UUID(as_uuid=True), nullable=True))
            batch_op.add_column(sa.Column("last_assigned_member_id", postgresql.UUID(as_uuid=True), nullable=True))
            batch_op.create_foreign_key("fk_task_definitions_default_assignee_id_users", "users", ["default_assignee_id"], ["id"])
            batch_op.create_foreign_key("fk_task_definitions_last_assigned_member_id_users", "users", ["last_assigned_member_id"], ["id"])
    else:
        op.add_column("task_instances", sa.Column("assigned_to", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key("fk_task_instances_assigned_to_users", "task_instances", "users", ["assigned_to"], ["id"])
        op.create_index("ix_task_instances_assigned_to", "task_instances", ["assigned_to"], unique=False)
        op.add_column("task_definitions", sa.Column("default_assignee_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.add_column("task_definitions", sa.Column("last_assigned_member_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key("fk_task_definitions_default_assignee_id_users", "task_definitions", "users", ["default_assignee_id"], ["id"])
        op.create_foreign_key("fk_task_definitions_last_assigned_member_id_users", "task_definitions", "users", ["last_assigned_member_id"], ["id"])

    # 4. Repoint 7 actor/creator FKs back to users.id
    for tbl, col, fk_name, ondelete in SIMPLE_ACTOR_FKS:
        fk_ondelete = "SET NULL" if ondelete == "SET NULL" else None
        if is_sqlite:
            with op.batch_alter_table(tbl, recreate="always") as batch_op:
                batch_op.drop_constraint(fk_name, type_="foreignkey")
                batch_op.create_foreign_key(f"fk_{tbl}_{col}_users", "users", [col], ["id"], ondelete=fk_ondelete)
        else:
            op.drop_constraint(fk_name, tbl, type_="foreignkey")
            op.create_foreign_key(f"fk_{tbl}_{col}_users", tbl, "users", [col], ["id"], ondelete=fk_ondelete)

    if is_sqlite:
        with op.batch_alter_table("events", recreate="always") as batch_op:
            batch_op.drop_constraint("fk_events_space_actor", type_="foreignkey")
            batch_op.create_foreign_key("fk_events_actor_id_users", "users", ["actor_id"], ["id"])
        _install_sqlite_event_triggers()
    else:
        op.drop_constraint("fk_events_space_actor", "events", type_="foreignkey")
        op.create_foreign_key("fk_events_actor_id_users", "events", "users", ["actor_id"], ["id"])
