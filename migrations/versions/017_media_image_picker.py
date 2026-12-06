"""media image picker: task_definition_id target, image_origin, provenance metadata, MEDIA_ADDED reward reason

Revision ID: 017_media_image_picker
Revises: 016_stabilization_integrity
Create Date: 2026-12-06 23:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "017_media_image_picker"
down_revision: Union[str, None] = "016_stabilization_integrity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    uuid_type = postgresql.UUID(as_uuid=True)

    if dialect == "postgresql":
        op.add_column("media_attachments", sa.Column("task_definition_id", uuid_type, nullable=True))
        op.add_column(
            "media_attachments",
            sa.Column("image_origin", sa.String(length=24), nullable=False, server_default="ACTUAL_PHOTO"),
        )
        op.add_column("media_attachments", sa.Column("source_provider", sa.String(length=40), nullable=True))
        op.add_column("media_attachments", sa.Column("source_url", sa.String(length=1000), nullable=True))
        op.add_column("media_attachments", sa.Column("source_author", sa.String(length=255), nullable=True))
        op.add_column("media_attachments", sa.Column("source_license", sa.String(length=120), nullable=True))
        op.add_column("media_attachments", sa.Column("source_license_url", sa.String(length=1000), nullable=True))
        op.add_column("media_attachments", sa.Column("source_attribution", sa.String(length=500), nullable=True))

        op.create_foreign_key(
            "fk_media_attachments_task_definition",
            "media_attachments",
            "task_definitions",
            ["task_definition_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_index("ix_media_attachments_task_definition_id", "media_attachments", ["task_definition_id"])
        op.create_index(
            "idx_media_space_task_def",
            "media_attachments",
            ["space_id", "task_definition_id", "created_at"],
        )
        op.drop_constraint("ck_media_attachments_target_present", "media_attachments", type_="check")
        op.create_check_constraint(
            "ck_media_attachments_target_present",
            "media_attachments",
            "item_id IS NOT NULL OR container_id IS NOT NULL OR recipe_id IS NOT NULL OR task_definition_id IS NOT NULL",
        )
        op.create_check_constraint(
            "ck_media_attachments_origin",
            "media_attachments",
            "image_origin IN ('ACTUAL_PHOTO', 'REPRESENTATIVE')",
        )

        op.drop_constraint("ck_reward_ledger_reason_code", "reward_ledger", type_="check")
        op.create_check_constraint(
            "ck_reward_ledger_reason_code",
            "reward_ledger",
            "reason_code IS NULL OR reason_code IN ('TASK_COMPLETED', 'QUEST_CLAIMED', 'REWARD_REDEEMED', 'MANUAL_ADJUSTMENT', 'MEDIA_ADDED')",
        )
    else:
        with op.batch_alter_table("media_attachments", schema=None) as batch_op:
            batch_op.add_column(sa.Column("task_definition_id", uuid_type, nullable=True))
            batch_op.add_column(
                sa.Column("image_origin", sa.String(length=24), nullable=False, server_default="ACTUAL_PHOTO")
            )
            batch_op.add_column(sa.Column("source_provider", sa.String(length=40), nullable=True))
            batch_op.add_column(sa.Column("source_url", sa.String(length=1000), nullable=True))
            batch_op.add_column(sa.Column("source_author", sa.String(length=255), nullable=True))
            batch_op.add_column(sa.Column("source_license", sa.String(length=120), nullable=True))
            batch_op.add_column(sa.Column("source_license_url", sa.String(length=1000), nullable=True))
            batch_op.add_column(sa.Column("source_attribution", sa.String(length=500), nullable=True))
            batch_op.create_foreign_key(
                "fk_media_attachments_task_definition",
                "task_definitions",
                ["task_definition_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch_op.create_index("ix_media_attachments_task_definition_id", ["task_definition_id"])
            batch_op.create_index(
                "idx_media_space_task_def",
                ["space_id", "task_definition_id", "created_at"],
            )
            batch_op.drop_constraint("ck_media_attachments_target_present", type_="check")
            batch_op.create_check_constraint(
                "ck_media_attachments_target_present",
                "item_id IS NOT NULL OR container_id IS NOT NULL OR recipe_id IS NOT NULL OR task_definition_id IS NOT NULL",
            )
            batch_op.create_check_constraint(
                "ck_media_attachments_origin",
                "image_origin IN ('ACTUAL_PHOTO', 'REPRESENTATIVE')",
            )

        with op.batch_alter_table("reward_ledger", schema=None) as batch_op:
            batch_op.drop_constraint("ck_reward_ledger_reason_code", type_="check")
            batch_op.create_check_constraint(
                "ck_reward_ledger_reason_code",
                "reason_code IS NULL OR reason_code IN ('TASK_COMPLETED', 'QUEST_CLAIMED', 'REWARD_REDEEMED', 'MANUAL_ADJUSTMENT', 'MEDIA_ADDED')",
            )
        # Re-install SQLite append-only triggers dropped by batch_alter_table table recreation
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
    dialect = bind.dialect.name

    if dialect == "postgresql":
        op.drop_constraint("ck_reward_ledger_reason_code", "reward_ledger", type_="check")
        op.create_check_constraint(
            "ck_reward_ledger_reason_code",
            "reward_ledger",
            "reason_code IS NULL OR reason_code IN ('TASK_COMPLETED', 'QUEST_CLAIMED', 'REWARD_REDEEMED', 'MANUAL_ADJUSTMENT')",
        )

        op.drop_constraint("ck_media_attachments_origin", "media_attachments", type_="check")
        op.drop_constraint("ck_media_attachments_target_present", "media_attachments", type_="check")
        op.create_check_constraint(
            "ck_media_attachments_target_present",
            "media_attachments",
            "item_id IS NOT NULL OR container_id IS NOT NULL OR recipe_id IS NOT NULL",
        )
        op.drop_index("idx_media_space_task_def", table_name="media_attachments")
        op.drop_index("ix_media_attachments_task_definition_id", table_name="media_attachments")
        op.drop_constraint("fk_media_attachments_task_definition", "media_attachments", type_="foreignkey")
        for col in (
            "source_attribution",
            "source_license_url",
            "source_license",
            "source_author",
            "source_url",
            "source_provider",
            "image_origin",
            "task_definition_id",
        ):
            op.drop_column("media_attachments", col)
    else:
        with op.batch_alter_table("reward_ledger", schema=None) as batch_op:
            batch_op.drop_constraint("ck_reward_ledger_reason_code", type_="check")
            batch_op.create_check_constraint(
                "ck_reward_ledger_reason_code",
                "reason_code IS NULL OR reason_code IN ('TASK_COMPLETED', 'QUEST_CLAIMED', 'REWARD_REDEEMED', 'MANUAL_ADJUSTMENT')",
            )
        # Re-install SQLite append-only triggers dropped by batch_alter_table table recreation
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

        with op.batch_alter_table("media_attachments", schema=None) as batch_op:
            batch_op.drop_constraint("ck_media_attachments_origin", type_="check")
            batch_op.drop_constraint("ck_media_attachments_target_present", type_="check")
            batch_op.create_check_constraint(
                "ck_media_attachments_target_present",
                "item_id IS NOT NULL OR container_id IS NOT NULL OR recipe_id IS NOT NULL",
            )
            batch_op.drop_index("idx_media_space_task_def")
            batch_op.drop_index("ix_media_attachments_task_definition_id")
            batch_op.drop_constraint("fk_media_attachments_task_definition", type_="foreignkey")
            for col in (
                "source_attribution",
                "source_license_url",
                "source_license",
                "source_author",
                "source_url",
                "source_provider",
                "image_origin",
                "task_definition_id",
            ):
                batch_op.drop_column(col)
