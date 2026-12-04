"""add media_attachments table for photo capture & thumbnails (EPIC UX-2)

Revision ID: 009_media_attachments
Revises: 008_recipes_meal_mvp
Create Date: 2026-12-03 12:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "009_media_attachments"
down_revision: Union[str, None] = "008_recipes_meal_mvp"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "media_attachments" not in existing_tables:
        op.create_table(
            "media_attachments",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("space_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("container_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("media_kind", sa.String(length=20), nullable=False, server_default="IMAGE"),
            sa.Column("original_filename", sa.String(length=255), nullable=True),
            sa.Column("mime_type", sa.String(length=80), nullable=False, server_default="image/webp"),
            sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("width", sa.Integer(), nullable=True),
            sa.Column("height", sa.Integer(), nullable=True),
            sa.Column("storage_relpath", sa.String(length=500), nullable=False),
            sa.Column("thumb_relpath", sa.String(length=500), nullable=True),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("media_kind IN ('IMAGE', 'DOCUMENT')", name="ck_media_attachments_kind"),
            sa.CheckConstraint("byte_size >= 0", name="ck_media_attachments_size_non_negative"),
            sa.CheckConstraint(
                "item_id IS NOT NULL OR container_id IS NOT NULL OR recipe_id IS NOT NULL",
                name="ck_media_attachments_target_present",
            ),
            sa.ForeignKeyConstraint(["space_id"], ["spaces.id"]),
            sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["container_id"], ["containers.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_media_attachments_space_id"), "media_attachments", ["space_id"], unique=False)
        op.create_index(op.f("ix_media_attachments_item_id"), "media_attachments", ["item_id"], unique=False)
        op.create_index(op.f("ix_media_attachments_container_id"), "media_attachments", ["container_id"], unique=False)
        op.create_index(op.f("ix_media_attachments_recipe_id"), "media_attachments", ["recipe_id"], unique=False)
        op.create_index(
            "idx_media_space_item", "media_attachments", ["space_id", "item_id", "created_at"], unique=False
        )
        op.create_index(
            "idx_media_space_container",
            "media_attachments",
            ["space_id", "container_id", "created_at"],
            unique=False,
        )
        op.create_index(
            "idx_media_space_recipe",
            "media_attachments",
            ["space_id", "recipe_id", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "media_attachments" in set(insp.get_table_names()):
        op.drop_index("idx_media_space_recipe", table_name="media_attachments")
        op.drop_index("idx_media_space_container", table_name="media_attachments")
        op.drop_index("idx_media_space_item", table_name="media_attachments")
        op.drop_index(op.f("ix_media_attachments_recipe_id"), table_name="media_attachments")
        op.drop_index(op.f("ix_media_attachments_container_id"), table_name="media_attachments")
        op.drop_index(op.f("ix_media_attachments_item_id"), table_name="media_attachments")
        op.drop_index(op.f("ix_media_attachments_space_id"), table_name="media_attachments")
        op.drop_table("media_attachments")
