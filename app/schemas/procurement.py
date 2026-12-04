from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.procurement import VALID_PROCUREMENT_SOURCES, VALID_PROCUREMENT_STATUSES
from app.schemas.common import (
    clean_iso_date_str,
    clean_item_domain,
    clean_quantity,
    clean_unit,
    ensure_utc_datetime,
)
from app.schemas.inventory import clean_item_name


def clean_currency(v: str | None) -> str:
    if v is None:
        return "NOK"
    cleaned = v.strip().upper()
    if len(cleaned) != 3 or not cleaned.isalpha():
        raise ValueError("currency must be a 3-letter ISO code (e.g. NOK)")
    return cleaned


def clean_money(v: Decimal | None) -> Decimal | None:
    if v is None:
        return None
    if v < 0:
        raise ValueError("Price cannot be negative")
    if not v.is_finite():
        raise ValueError("Price must be a finite number")
    if v >= Decimal("10000000000"):
        raise ValueError("Price exceeds maximum supported limit")
    return v.quantize(Decimal("0.01"))


def clean_procurement_status(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_PROCUREMENT_STATUSES:
        raise ValueError(f"Invalid status '{cleaned}'. Allowed: {sorted(VALID_PROCUREMENT_STATUSES)}")
    return cleaned


def clean_procurement_source(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_PROCUREMENT_SOURCES:
        raise ValueError(f"Invalid source '{cleaned}'. Allowed: {sorted(VALID_PROCUREMENT_SOURCES)}")
    return cleaned


class ProcurementItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    status: str = Field(default="PLANNED", max_length=20)
    source: str = Field(default="MANUAL", max_length=30)
    domain: str | None = Field(default=None, max_length=20)
    quantity: Decimal = Field(default=Decimal("1.00"), ge=0)
    unit: str = Field(default="pcs", max_length=20)
    category: str | None = Field(default=None, max_length=80)
    linked_item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    preferred_container_id: uuid.UUID | None = None
    estimated_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="NOK", max_length=3)
    notes: str | None = None

    @field_validator("domain")
    @classmethod
    def _val_domain(cls, v: str | None) -> str | None:
        return clean_item_domain(v)

    @field_validator("title")
    @classmethod
    def _val_title(cls, v: str) -> str:
        res = clean_item_name(v)
        assert res is not None
        return res

    @field_validator("status")
    @classmethod
    def _val_status(cls, v: str) -> str:
        res = clean_procurement_status(v)
        assert res is not None
        return res

    @field_validator("source")
    @classmethod
    def _val_source(cls, v: str) -> str:
        res = clean_procurement_source(v)
        assert res is not None
        return res

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal) -> Decimal:
        res = clean_quantity(v)
        assert res is not None
        return res

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str) -> str:
        res = clean_unit(v)
        assert res is not None
        return res

    @field_validator("estimated_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str) -> str:
        return clean_currency(v)


class ProcurementItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=150)
    status: str | None = Field(default=None, max_length=20)
    domain: str | None = Field(default=None, max_length=20)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=20)
    category: str | None = Field(default=None, max_length=80)
    linked_item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    preferred_container_id: uuid.UUID | None = None
    estimated_price: Decimal | None = Field(default=None, ge=0)
    actual_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    notes: str | None = None

    @field_validator("domain")
    @classmethod
    def _val_domain(cls, v: str | None) -> str | None:
        return clean_item_domain(v)

    @field_validator("title")
    @classmethod
    def _val_title(cls, v: str | None) -> str | None:
        return clean_item_name(v)

    @field_validator("status")
    @classmethod
    def _val_status(cls, v: str | None) -> str | None:
        return clean_procurement_status(v)

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("unit")
    @classmethod
    def _val_unit(cls, v: str | None) -> str | None:
        return clean_unit(v)

    @field_validator("estimated_price", "actual_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str | None) -> str | None:
        return clean_currency(v) if v is not None else None


class ProcurementItemOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    title: str
    status: str
    source: str
    domain: str | None = None
    quantity: Decimal
    unit: str
    category: str | None = None
    linked_item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    linked_item_name: str | None = None
    linked_item_quantity: Decimal | None = None
    linked_item_unit: str | None = None
    linked_item_status: str | None = None
    preferred_container_id: uuid.UUID | None = None
    preferred_container_name: str | None = None
    preferred_container_path: str | None = None
    source_task_instance_id: uuid.UUID | None = None
    trip_id: uuid.UUID | None = None
    estimated_price: Decimal | None = None
    actual_price: Decimal | None = None
    currency: str
    notes: str | None = None
    purchased_at: datetime | None = None
    received_at: datetime | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def _val_req_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)

    @field_validator("purchased_at", "received_at", mode="after")
    @classmethod
    def _val_opt_utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_datetime(v) if v is not None else None


class ProcurementSummaryOut(BaseModel):
    suggested_count: int = 0
    planned_count: int = 0
    in_cart_count: int = 0
    purchased_count: int = 0
    received_count: int = 0
    estimated_total: Decimal = Decimal("0.00")
    currency: str = "NOK"


class ProcurementListOut(BaseModel):
    items: list[ProcurementItemOut] = Field(default_factory=list)
    summary: ProcurementSummaryOut


class CompleteTripItemOverride(BaseModel):
    procurement_item_id: uuid.UUID
    quantity: Decimal | None = Field(default=None, ge=0)
    actual_price: Decimal | None = Field(default=None, ge=0)
    target_container_id: uuid.UUID | None = None
    expiry_date: str | None = None
    create_new_lot: bool = False

    @field_validator("expiry_date")
    @classmethod
    def _val_expiry(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="expiry_date")

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("actual_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)


class CompleteTripRequest(BaseModel):
    item_ids: list[uuid.UUID] | None = None
    store_name: str | None = Field(default=None, max_length=120)
    total_actual_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="NOK", max_length=3)
    notes: str | None = None
    auto_receive: bool = True
    default_container_id: uuid.UUID | None = None
    item_overrides: list[CompleteTripItemOverride] = Field(default_factory=list)

    @field_validator("total_actual_price")
    @classmethod
    def _val_total_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str) -> str:
        return clean_currency(v)


class ShoppingTripOut(BaseModel):
    id: uuid.UUID
    space_id: uuid.UUID
    store_name: str | None = None
    total_actual_price: Decimal | None = None
    currency: str
    notes: str | None = None
    completed_by: uuid.UUID | None = None
    completed_at: datetime
    created_at: datetime
    item_count: int = 0

    model_config = ConfigDict(from_attributes=True)

    @field_validator("completed_at", "created_at", mode="after")
    @classmethod
    def _val_utc(cls, v: datetime) -> datetime:
        return ensure_utc_datetime(v)


class CompleteTripResponse(BaseModel):
    trip: ShoppingTripOut
    items: list[ProcurementItemOut] = Field(default_factory=list)
    purchased_count: int
    received_count: int
    pending_receive_count: int


class ReceiveProcurementItemRequest(BaseModel):
    container_id: uuid.UUID | None = None
    quantity: Decimal | None = Field(default=None, ge=0)
    actual_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    expiry_date: str | None = None
    create_new_lot: bool = False

    @field_validator("expiry_date")
    @classmethod
    def _val_expiry(cls, v: str | None) -> str | None:
        return clean_iso_date_str(v, field_name="expiry_date")

    @field_validator("quantity")
    @classmethod
    def _val_qty(cls, v: Decimal | None) -> Decimal | None:
        return clean_quantity(v)

    @field_validator("actual_price")
    @classmethod
    def _val_price(cls, v: Decimal | None) -> Decimal | None:
        return clean_money(v)

    @field_validator("currency")
    @classmethod
    def _val_currency(cls, v: str | None) -> str | None:
        return clean_currency(v) if v is not None else None
