import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.models.base import Base, SpaceScopedMixin, TimestampMixin

VALID_ITEM_STATUSES: set[str] = {
    "AVAILABLE",
    "IN_USE",
    "CONSUMED",
    "LOST",
    "DAMAGED",
    "DISPOSED",
    "ARCHIVED",
    "MAINTENANCE",
    "RESERVED",
    "BORROWED",
    "STORED",
}
VALID_TEMPLATE_DOMAINS: set[str] = {"ASSET", "CONSUMABLE", "FOOD"}
VALID_ITEM_DOMAINS: set[str] = VALID_TEMPLATE_DOMAINS
VALID_PRECISION_LEVELS: set[str] = {"CONFIRMED", "ESTIMATED", "AVAILABLE_ONLY", "UNCONFIRMED"}


class Container(SpaceScopedMixin, Base):
    __tablename__ = "containers"
    __table_args__ = (
        UniqueConstraint("space_id", "code", name="uq_space_container_code"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_containers_no_self_parent"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("containers.id"), nullable=True, index=True)

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str | None] = mapped_column(String(50), nullable=True)  # Unik QR/Slug per space
    container_type: Mapped[str] = mapped_column(String(30), nullable=False)  # LOCATION, CONTAINER, etc.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    # Selvrefererende relasjon for å hente under-bokser (barn)
    children: Mapped[list["Container"]] = relationship("Container", backref="parent", remote_side=[id])

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Container name cannot be empty or whitespace only")
            return val
        return value

    @validates("code")
    def validate_code(self, key, value):
        if value is not None:
            val = value.strip()
            return val if val else None
        return None


class Item(SpaceScopedMixin, Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_items_quantity_non_negative"),
        CheckConstraint("domain IN ('ASSET', 'CONSUMABLE', 'FOOD')", name="ck_items_domain"),
        CheckConstraint(
            "precision_level IN ('CONFIRMED', 'ESTIMATED', 'AVAILABLE_ONLY', 'UNCONFIRMED')",
            name="ck_items_precision_level",
        ),
        Index("idx_items_space_domain", "space_id", "domain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    container_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("containers.id"), nullable=False, index=True)

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    domain: Mapped[str] = mapped_column(String(20), nullable=False, default="ASSET", server_default="ASSET")
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"), nullable=True, index=True
    )
    precision_level: Mapped[str] = mapped_column(
        String(20), nullable=False, default="CONFIRMED", server_default="CONFIRMED"
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("1.00"))
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    status: Mapped[str] = mapped_column(String(30), default="AVAILABLE")

    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Merk: Kolonnen i DB heter 'metadata', men vi kaller egenskapen 'item_metadata' i Python for å unngå konflikt med SQLAlchemy Base.metadata
    item_metadata: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    template: Mapped["ItemTemplate | None"] = relationship("ItemTemplate", foreign_keys=[template_id])

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Item name cannot be empty or whitespace only")
            return val
        return value

    @validates("quantity")
    def validate_quantity(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("Item quantity cannot be negative")
            return dec_val
        return value

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ITEM_STATUSES:
                raise ValueError(f"Invalid item status '{value}'. Allowed: {sorted(VALID_ITEM_STATUSES)}")
            return val
        return value

    @validates("domain")
    def validate_domain(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ITEM_DOMAINS:
                raise ValueError(f"Invalid item domain '{value}'. Allowed: {sorted(VALID_ITEM_DOMAINS)}")
            return val
        return "ASSET"

    @validates("precision_level")
    def validate_precision_level(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_PRECISION_LEVELS:
                raise ValueError(
                    f"Invalid item precision_level '{value}'. Allowed: {sorted(VALID_PRECISION_LEVELS)}"
                )
            return val
        return "CONFIRMED"


class ItemTemplate(SpaceScopedMixin, TimestampMixin, Base):
    __tablename__ = "item_templates"
    __table_args__ = (
        UniqueConstraint("space_id", "name", name="uq_space_item_template_name"),
        CheckConstraint("default_quantity >= 0", name="ck_item_template_qty_non_negative"),
        CheckConstraint(
            "domain IN ('ASSET', 'CONSUMABLE', 'FOOD')",
            name="ck_item_template_domain",
        ),
        Index("idx_item_templates_space_domain", "space_id", "domain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    domain: Mapped[str] = mapped_column(String(20), nullable=False, default="ASSET")
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)

    default_quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1.00"))
    default_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    default_tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    default_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    preferred_container_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("containers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("space_memberships.id", name="fk_item_templates_created_by_membership", ondelete="RESTRICT"),
        nullable=True,
    )

    preferred_container: Mapped["Container | None"] = relationship("Container", foreign_keys=[preferred_container_id])

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Template name cannot be empty or whitespace only")
            return val
        return value

    @validates("domain")
    def validate_domain(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_TEMPLATE_DOMAINS:
                raise ValueError(f"Invalid template domain '{value}'. Allowed: {sorted(VALID_TEMPLATE_DOMAINS)}")
            return val
        return "ASSET"

    @validates("default_quantity")
    def validate_default_quantity(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("Template default_quantity cannot be negative")
            return dec_val
        return value
