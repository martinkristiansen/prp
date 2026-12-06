"""allow passive MemberProfile rows in reward_ledger (nullable member_id + target check, People Foundations Inc 2)

Revision ID: 013_passive_rewards
Revises: 012_people_backfill
Create Date: 2026-12-06 10:45:00.000000

"""
import os
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "013_passive_rewards"
down_revision: Union[str, None] = "012_people_backfill"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    rl_cols = {c["name"]: c for c in insp.get_columns("reward_ledger")}
    rl_checks = {ck["name"] for ck in insp.get_check_constraints("reward_ledger")}
    rl_indexes = {idx["name"] for idx in insp.get_indexes("reward_ledger")}

    with op.batch_alter_table("reward_ledger", recreate=recreate_mode) as batch_op:
        if "member_id" in rl_cols and not rl_cols["member_id"].get("nullable", True):
            batch_op.alter_column(
                "member_id",
                existing_type=postgresql.UUID(as_uuid=True),
                nullable=True,
            )
        if "ck_reward_ledger_target_present" not in rl_checks:
            batch_op.create_check_constraint(
                "ck_reward_ledger_target_present",
                "member_id IS NOT NULL OR member_profile_id IS NOT NULL",
            )

    insp = sa.inspect(bind)
    rl_indexes = {idx["name"] for idx in insp.get_indexes("reward_ledger")}
    if "idx_reward_ledger_profile" not in rl_indexes:
        op.create_index(
            "idx_reward_ledger_profile",
            "reward_ledger",
            ["space_id", "member_profile_id", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    if os.getenv("PRP_ALLOW_UNSAFE_DOWNGRADE") != "1":
        passive_ledger_count = bind.execute(
            sa.text("SELECT COUNT(*) FROM reward_ledger WHERE member_id IS NULL")
        ).scalar_one()
        if passive_ledger_count > 0:
            raise RuntimeError(
                f"Refusing destructive downgrade of 013_passive_rewards: "
                f"{passive_ledger_count} passive reward_ledger rows have member_id IS NULL. "
                "Restore from a pre-upgrade backup instead, or set PRP_ALLOW_UNSAFE_DOWNGRADE=1 to override."
            )
    insp = sa.inspect(bind)
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    rl_indexes = {idx["name"] for idx in insp.get_indexes("reward_ledger")}
    if "idx_reward_ledger_profile" in rl_indexes:
        op.drop_index("idx_reward_ledger_profile", table_name="reward_ledger")

    rl_checks = {ck["name"] for ck in insp.get_check_constraints("reward_ledger")}
    with op.batch_alter_table("reward_ledger", recreate=recreate_mode) as batch_op:
        if "ck_reward_ledger_target_present" in rl_checks:
            batch_op.drop_constraint("ck_reward_ledger_target_present", type_="check")
        batch_op.alter_column(
            "member_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=False,
        )
