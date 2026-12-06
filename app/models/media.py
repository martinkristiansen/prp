import uuid
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.models.base import Base, SpaceScopedMixin

VALID_MEDIA_KINDS: set[str] = {"IMAGE", "DOCUMENT"}


class MediaAttachment(SpaceScopedMixin, Base):
    __tablename__ = "media_attachments"
    __table_args__ = (
        CheckConstraint("media_kind IN ('IMAGE', 'DOCUMENT')", name="ck_media_attachments_kind"),
        CheckConstraint("byte_size >= 0", name="ck_media_attachments_size_non_negative"),
        CheckConstraint(
            "item_id IS NOT NULL OR container_id IS NOT NULL OR recipe_id IS NOT NULL",
            name="ck_media_attachments_target_present",
        ),
        Index("idx_media_space_item", "space_id", "item_id", "created_at"),
        Index("idx_media_space_container", "space_id", "container_id", "created_at"),
        Index("idx_media_space_recipe", "space_id", "recipe_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), nullable=True, index=True
    )
    container_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("containers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), nullable=True, index=True
    )

    media_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="IMAGE")
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False, default="image/webp")
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    storage_relpath: Mapped[str] = mapped_column(String(500), nullable=False)
    thumb_relpath: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("space_memberships.id", name="fk_media_uploaded_by_membership", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    @validates("media_kind")
    def validate_media_kind(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_MEDIA_KINDS:
                raise ValueError(f"Invalid media_kind '{value}'. Allowed: {sorted(VALID_MEDIA_KINDS)}")
            return val
        return "IMAGE"
