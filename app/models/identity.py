import uuid
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.models.base import Base, SpaceScopedMixin

VALID_SPACE_MODULES: set[str] = {
    "inventory",
    "tasks",
    "procurement",
    "food",
    "integrations",
}


class Space(Base):
    __tablename__ = "spaces"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Role(SpaceScopedMixin, Base):
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("space_id", "name", name="uq_space_role_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)  # f.eks. OWNER, MEMBER


class User(SpaceScopedMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("space_id", "subject_id", name="uq_space_user_subject"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), nullable=False)
    subject_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)

    role: Mapped["Role"] = relationship("Role", lazy="joined")
    # Auth håndteres eksternt (Header), så vi lagrer ikke passord.


class SpaceModule(SpaceScopedMixin, Base):
    __tablename__ = "space_modules"
    __table_args__ = (
        UniqueConstraint("space_id", "module_key", name="uq_space_modules_space_key"),
        CheckConstraint(
            "module_key IN ('inventory', 'tasks', 'procurement', 'food', 'integrations')",
            name="ck_space_modules_valid_key",
        ),
        Index("idx_space_modules_space_enabled", "space_id", "enabled"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    module_key: Mapped[str] = mapped_column(String(50), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    config_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    @validates("module_key")
    def validate_module_key(self, key, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("module_key must be a non-empty string")
        normalized = value.strip().lower()
        if normalized not in VALID_SPACE_MODULES:
            raise ValueError(
                f"Invalid module_key '{value}'. Allowed: {sorted(VALID_SPACE_MODULES)}"
            )
        return normalized
