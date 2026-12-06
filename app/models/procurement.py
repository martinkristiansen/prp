import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.models.base import Base, SpaceScopedMixin, TimestampMixin
from app.models.inventory import VALID_ITEM_DOMAINS

VALID_PROCUREMENT_STATUSES: set[str] = {"SUGGESTED", "PLANNED", "IN_CART", "PURCHASED", "RECEIVED", "CANCELLED"}
ACTIVE_PROCUREMENT_STATUSES: set[str] = {"SUGGESTED", "PLANNED", "IN_CART"}
VALID_PROCUREMENT_SOURCES: set[str] = {"MANUAL", "TASK_RESTOCK", "LOW_STOCK", "MEAL_PLAN"}


class ShoppingTrip(SpaceScopedMixin, Base):
    __tablename__ = "shopping_trips"
    __table_args__ = (
        CheckConstraint(
            "total_actual_price IS NULL OR total_actual_price >= 0",
            name="ck_shopping_trip_total_non_negative",
        ),
        Index("idx_shopping_trips_space_completed", "space_id", "completed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    total_actual_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="NOK")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("space_memberships.id", name="fk_shopping_trips_completed_by_membership", ondelete="RESTRICT"),
        nullable=True,
    )
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    items: Mapped[list["ProcurementItem"]] = relationship("ProcurementItem", back_populates="trip")

    @validates("total_actual_price")
    def validate_total_actual_price(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("total_actual_price cannot be negative")
            return dec_val
        return value

    @validates("currency")
    def validate_currency(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if len(val) != 3:
                raise ValueError("currency must be a 3-letter ISO code")
            return val
        return "NOK"


class ProcurementItem(SpaceScopedMixin, TimestampMixin, Base):
    __tablename__ = "procurement_items"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_procurement_quantity_non_negative"),
        CheckConstraint(
            "estimated_price IS NULL OR estimated_price >= 0",
            name="ck_procurement_est_price_non_negative",
        ),
        CheckConstraint(
            "actual_price IS NULL OR actual_price >= 0",
            name="ck_procurement_act_price_non_negative",
        ),
        CheckConstraint(
            "status IN ('SUGGESTED', 'PLANNED', 'IN_CART', 'PURCHASED', 'RECEIVED', 'CANCELLED')",
            name="ck_procurement_status",
        ),
        CheckConstraint(
            "source IN ('MANUAL', 'TASK_RESTOCK', 'LOW_STOCK', 'MEAL_PLAN')",
            name="ck_procurement_source",
        ),
        CheckConstraint(
            "domain IS NULL OR domain IN ('ASSET', 'CONSUMABLE', 'FOOD')",
            name="ck_procurement_domain",
        ),
        Index("idx_procurement_space_status", "space_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PLANNED")
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="MANUAL")
    domain: Mapped[str | None] = mapped_column(String(20), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1.00"))
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)

    linked_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"), nullable=True, index=True
    )
    preferred_container_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("containers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_task_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True
    )
    trip_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("shopping_trips.id", ondelete="SET NULL"), nullable=True, index=True
    )

    estimated_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    actual_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="NOK")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    purchased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("space_memberships.id", name="fk_procurement_items_created_by_membership", ondelete="RESTRICT"),
        nullable=True,
    )

    linked_item: Mapped["Item | None"] = relationship("Item", foreign_keys=[linked_item_id])
    template: Mapped["ItemTemplate | None"] = relationship("ItemTemplate", foreign_keys=[template_id])
    preferred_container: Mapped["Container | None"] = relationship("Container", foreign_keys=[preferred_container_id])
    trip: Mapped["ShoppingTrip | None"] = relationship("ShoppingTrip", back_populates="items")

    @validates("domain")
    def validate_domain(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ITEM_DOMAINS:
                raise ValueError(f"Invalid procurement domain '{value}'. Allowed: {sorted(VALID_ITEM_DOMAINS)}")
            return val
        return None

    @validates("title")
    def validate_title(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Procurement title cannot be empty or whitespace only")
            return val
        return value

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_PROCUREMENT_STATUSES:
                raise ValueError(f"Invalid procurement status '{value}'. Allowed: {sorted(VALID_PROCUREMENT_STATUSES)}")
            return val
        return value

    @validates("source")
    def validate_source(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_PROCUREMENT_SOURCES:
                raise ValueError(f"Invalid procurement source '{value}'. Allowed: {sorted(VALID_PROCUREMENT_SOURCES)}")
            return val
        return value

    @validates("quantity")
    def validate_quantity(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("Procurement quantity cannot be negative")
            return dec_val
        return value

    @validates("estimated_price", "actual_price")
    def validate_prices(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError(f"{key} cannot be negative")
            return dec_val
        return value

    @validates("currency")
    def validate_currency(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if len(val) != 3:
                raise ValueError("currency must be a 3-letter ISO code")
            return val
        return "NOK"
