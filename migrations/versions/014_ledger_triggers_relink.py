"""add space_memberships.original_profile_id and reward_ledger append-only triggers (People Foundations Inc 3)

Revision ID: 014_ledger_triggers_relink
Revises: 013_passive_rewards
Create Date: 2026-12-06 11:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "014_ledger_triggers_relink"
down_revision: Union[str, None] = "013_passive_rewards"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    sm_cols = {c["name"] for c in insp.get_columns("space_memberships")}
    if "original_profile_id" not in sm_cols:
        with op.batch_alter_table("space_memberships", recreate=recreate_mode) as batch_op:
            batch_op.add_column(
                sa.Column("original_profile_id", postgresql.UUID(as_uuid=True), nullable=True)
            )

    # Idempotently backfill original_profile_id from currently linked member_profiles (OD-18)
    bind.execute(
        sa.text(
            """
            UPDATE space_memberships
            SET original_profile_id = (
                SELECT mp.id
                FROM member_profiles mp
                WHERE mp.space_id = space_memberships.space_id
                  AND mp.membership_id = space_memberships.id
                LIMIT 1
            )
            WHERE original_profile_id IS NULL
              AND EXISTS (
                SELECT 1
                FROM member_profiles mp
                WHERE mp.space_id = space_memberships.space_id
                  AND mp.membership_id = space_memberships.id
              )
            """
        )
    )

    # Install DB-level append-only immutability triggers on reward_ledger (PPL-060)
    if bind.dialect.name == "postgresql":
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
    elif bind.dialect.name == "sqlite":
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


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_truncate ON reward_ledger;"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_update_delete ON reward_ledger;"))
        op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_reward_ledger_modification();"))
    elif bind.dialect.name == "sqlite":
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_delete;"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS prevent_reward_ledger_update;"))

    sm_cols = {c["name"] for c in insp.get_columns("space_memberships")}
    if "original_profile_id" in sm_cols:
        with op.batch_alter_table("space_memberships", recreate=recreate_mode) as batch_op:
            batch_op.drop_column("original_profile_id")
