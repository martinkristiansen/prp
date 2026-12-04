"""add space_modules table for per-Space module toggles (Modularization Phase 1)

Revision ID: 010_space_modules
Revises: 009_media_attachments
Create Date: 2026-12-04 23:55:00.000000

"""
from typing import Sequence, Union
import uuid
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "010_space_modules"
down_revision: Union[str, None] = "009_media_attachments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_MODULE_KEYS: tuple[str, ...] = (
    "inventory",
    "tasks",
    "procurement",
    "food",
    "integrations",
)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "space_modules" not in existing_tables:
        op.create_table(
            "space_modules",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("module_key", sa.String(length=50), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("config_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "module_key IN ('inventory', 'tasks', 'procurement', 'food', 'integrations')",
                name="ck_space_modules_valid_key",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("space_id", "module_key", name="uq_space_modules_space_key"),
        )
        op.create_index(op.f("ix_space_modules_space_id"), "space_modules", ["space_id"], unique=False)
        op.create_index(
            "idx_space_modules_space_enabled",
            "space_modules",
            ["space_id", "enabled"],
            unique=False,
        )

    # Idempotent backfill for all existing Spaces so existing behavior remains unchanged
    spaces_tbl = sa.table("spaces", sa.column("id", postgresql.UUID(as_uuid=True)))
    space_modules_tbl = sa.table(
        "space_modules",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("module_key", sa.String(length=50)),
        sa.column("enabled", sa.Boolean()),
        sa.column("config_json", postgresql.JSONB(astext_type=sa.Text())),
    )

    existing_space_ids = [
        uuid.UUID(str(row[0])) for row in bind.execute(sa.select(spaces_tbl.c.id)).all()
    ]
    existing_pairs = {
        (uuid.UUID(str(row[0])), str(row[1]))
        for row in bind.execute(
            sa.select(space_modules_tbl.c.space_id, space_modules_tbl.c.module_key)
        ).all()
    }

    rows_to_insert: list[dict] = []
    for sid in existing_space_ids:
        for mod_key in DEFAULT_MODULE_KEYS:
            if (sid, mod_key) not in existing_pairs:
                rows_to_insert.append(
                    {
                        "id": uuid.uuid4(),
                        "space_id": sid,
                        "module_key": mod_key,
                        "enabled": True,
                        "config_json": {},
                    }
                )

    if rows_to_insert:
        op.bulk_insert(space_modules_tbl, rows_to_insert)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "space_modules" in set(insp.get_table_names()):
        op.drop_index("idx_space_modules_space_enabled", table_name="space_modules")
        op.drop_index(op.f("ix_space_modules_space_id"), table_name="space_modules")
        op.drop_table("space_modules")
