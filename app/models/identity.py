import uuid
from datetime import datetime
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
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

VALID_USER_ACCOUNT_STATUSES: set[str] = {"ACTIVE", "SUSPENDED", "ERASED"}
VALID_SPACE_MEMBERSHIP_STATUSES: set[str] = {"ACTIVE", "REVOKED"}
VALID_MEMBER_PROFILE_KINDS: set[str] = {"RESIDENT", "GUEST"}
VALID_MEMBER_PROFILE_STATUSES: set[str] = {"ACTIVE", "ARCHIVED", "EXPIRED", "ERASED"}


class Space(Base):
    __tablename__ = "spaces"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Role(SpaceScopedMixin, Base):
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("space_id", "name", name="uq_space_role_name"),
        UniqueConstraint("space_id", "id", name="uq_roles_space_id_id"),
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


class UserAccount(Base):
    """
    Instance-level authentication identity (explicit, isolated exception to SpaceScopedMixin).
    Distinguishes the trusted identity provider namespace (`identity_provider`) from the proxy transport boundary.
    """

    __tablename__ = "user_accounts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE', 'SUSPENDED', 'ERASED')",
            name="ck_user_accounts_status",
        ),
        CheckConstraint(
            "(status = 'ERASED' AND subject_id IS NULL) OR (status != 'ERASED' AND subject_id IS NOT NULL)",
            name="ck_user_accounts_status_subject",
        ),
        Index(
            "uq_user_accounts_provider_subject",
            "identity_provider",
            "subject_id",
            unique=True,
            postgresql_where=text("subject_id IS NOT NULL"),
            sqlite_where=text("subject_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    identity_provider: Mapped[str] = mapped_column(String(100), nullable=False)
    subject_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            normalized = value.strip().upper()
            if normalized not in VALID_USER_ACCOUNT_STATUSES:
                raise ValueError(
                    f"Invalid UserAccount status '{value}'. Allowed: {sorted(VALID_USER_ACCOUNT_STATUSES)}"
                )
            return normalized
        return value


class SpaceMembership(SpaceScopedMixin, Base):
    """
    Space-scoped access & RBAC authorization binding between a UserAccount, Space, and Role.
    Preserves legacy `users.id` 1:1 during migration so append-only Event.actor_id stays untouched.
    """

    __tablename__ = "space_memberships"
    __table_args__ = (
        UniqueConstraint("space_id", "id", name="uq_space_memberships_space_id_id"),
        ForeignKeyConstraint(
            ["space_id", "role_id"],
            ["roles.space_id", "roles.id"],
            name="fk_space_memberships_space_role",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'REVOKED')",
            name="ck_space_memberships_status",
        ),
        CheckConstraint(
            "(status != 'ACTIVE') OR (user_account_id IS NOT NULL)",
            name="ck_space_memberships_active_has_account",
        ),
        Index(
            "uq_space_memberships_space_account",
            "space_id",
            "user_account_id",
            unique=True,
            postgresql_where=text("user_account_id IS NOT NULL"),
            sqlite_where=text("user_account_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    user_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    original_profile_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user_account: Mapped["UserAccount | None"] = relationship("UserAccount", foreign_keys=[user_account_id])
    role: Mapped["Role"] = relationship(
        "Role",
        primaryjoin="and_(SpaceMembership.role_id == Role.id, SpaceMembership.space_id == Role.space_id)",
        foreign_keys="[SpaceMembership.space_id, SpaceMembership.role_id]",
        viewonly=True,
    )

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            normalized = value.strip().upper()
            if normalized not in VALID_SPACE_MEMBERSHIP_STATUSES:
                raise ValueError(
                    f"Invalid SpaceMembership status '{value}'. Allowed: {sorted(VALID_SPACE_MEMBERSHIP_STATUSES)}"
                )
            return normalized
        return value


class MemberProfile(SpaceScopedMixin, Base):
    """
    Space-local human participant independent of login capability.
    Optional 0..1 link to SpaceMembership enforced by composite Space-scoped FK (MATCH SIMPLE, ON DELETE RESTRICT).
    """

    __tablename__ = "member_profiles"
    __table_args__ = (
        UniqueConstraint("space_id", "id", name="uq_member_profiles_space_id_id"),
        ForeignKeyConstraint(
            ["space_id", "membership_id"],
            ["space_memberships.space_id", "space_memberships.id"],
            name="fk_member_profiles_space_membership",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "profile_kind IN ('RESIDENT', 'GUEST')",
            name="ck_member_profiles_kind",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED', 'EXPIRED', 'ERASED')",
            name="ck_member_profiles_status",
        ),
        CheckConstraint(
            "(status = 'ERASED' AND display_name IS NULL) OR (status != 'ERASED' AND display_name IS NOT NULL)",
            name="ck_member_profiles_erased_name",
        ),
        Index(
            "uq_member_profiles_space_membership",
            "space_id",
            "membership_id",
            unique=True,
            postgresql_where=text("membership_id IS NOT NULL"),
            sqlite_where=text("membership_id IS NOT NULL"),
        ),
        Index("idx_member_profiles_space_status", "space_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    membership_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    profile_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="RESIDENT")
    household_role: Mapped[str | None] = mapped_column(String(30), nullable=True)
    eligible_for_rotation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    membership: Mapped["SpaceMembership | None"] = relationship(
        "SpaceMembership",
        primaryjoin="and_(MemberProfile.membership_id == SpaceMembership.id, MemberProfile.space_id == SpaceMembership.space_id)",
        foreign_keys="[MemberProfile.space_id, MemberProfile.membership_id]",
        viewonly=True,
    )

    @validates("profile_kind")
    def validate_profile_kind(self, key, value):
        if value is not None:
            normalized = value.strip().upper()
            if normalized not in VALID_MEMBER_PROFILE_KINDS:
                raise ValueError(
                    f"Invalid profile_kind '{value}'. Allowed: {sorted(VALID_MEMBER_PROFILE_KINDS)}"
                )
            return normalized
        return value

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            normalized = value.strip().upper()
            if normalized not in VALID_MEMBER_PROFILE_STATUSES:
                raise ValueError(
                    f"Invalid MemberProfile status '{value}'. Allowed: {sorted(VALID_MEMBER_PROFILE_STATUSES)}"
                )
            return normalized
        return value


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
