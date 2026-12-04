import uuid
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Select, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SpaceScopedMixin:
    """Mixin enforcing mandatory `space_id` foreign key and providing Space-scoped query helper."""

    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)

    @classmethod
    def for_space(cls, space_id: uuid.UUID) -> Select:
        return select(cls).where(cls.space_id == space_id)


class TimestampMixin:
    """Standard timezone-aware creation/update timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
