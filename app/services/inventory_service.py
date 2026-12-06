from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Container, Item, ItemTemplate
from app.schemas.inventory import ItemCreate, ItemUpdate
from app.services.event_service import emit_event
from app.services.unit_service import convert_quantity, normalize_unit_key


class InventoryNotFoundError(LookupError):
    """Raised when a container or item is not found in the active space (404)."""


class InventoryValidationError(ValueError):
    """Raised when an inventory operation violates domain validation rules (400)."""

    def __init__(self, message: str, error_code: str | None = None):
        super().__init__(message)
        self.error_code = error_code


def _quantize_qty(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _maybe_trigger_restock(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item: Item,
    source: str,
    source_task_instance_id: uuid.UUID | None = None,
) -> None:
    from app.services.procurement_service import maybe_create_restock_suggestion

    maybe_create_restock_suggestion(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        item=item,
        source=source,
        source_task_instance_id=source_task_instance_id,
    )


def create_item(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    container_id: uuid.UUID,
    payload: ItemCreate,
    extra_event_payload: dict[str, Any] | None = None,
) -> Item:
    """
    Creates an Item inside a space-validated Container and emits ITEM_CREATED.
    Flushes to the current session without committing so callers can compose atomic transactions.
    """
    container = session.execute(
        select(Container).where(
            Container.id == container_id,
            Container.space_id == space_id,
        )
    ).scalar_one_or_none()
    if not container:
        raise InventoryNotFoundError("Container not found in this space")

    if payload.container_id is not None and payload.container_id != container_id:
        raise InventoryValidationError(
            "Mismatched container_id in route parameter and request payload",
            error_code="ERR_CONTAINER_MISMATCH",
        )

    tpl: ItemTemplate | None = None
    if payload.template_id is not None:
        tpl = session.execute(
            select(ItemTemplate).where(
                ItemTemplate.id == payload.template_id,
                ItemTemplate.space_id == space_id,
            )
        ).scalar_one_or_none()
        if not tpl:
            raise InventoryValidationError(
                "Template not found in this space",
                error_code="ERR_TEMPLATE_NOT_FOUND",
            )

    resolved_domain = payload.domain or (tpl.domain if tpl else "ASSET")
    meta = dict(payload.item_metadata)
    if resolved_domain == "FOOD" and "ingredient_key" not in meta:
        if tpl is not None:
            tpl_meta = tpl.default_metadata if isinstance(tpl.default_metadata, dict) else {}
            raw_k = tpl_meta.get("ingredient_key")
            meta["ingredient_key"] = (
                raw_k.strip().lower() if isinstance(raw_k, str) and raw_k.strip() else tpl.name.strip().lower()
            )
        else:
            meta["ingredient_key"] = payload.name.strip().lower()

    item = Item(
        id=uuid.uuid4(),
        space_id=space_id,
        container_id=container_id,
        name=payload.name,
        domain=resolved_domain,
        template_id=payload.template_id,
        precision_level=payload.precision_level,
        quantity=_quantize_qty(payload.quantity),
        unit=payload.unit,
        status=payload.status,
        tags=list(payload.tags),
        item_metadata=meta,
    )
    session.add(item)
    session.flush()

    event_payload: dict[str, Any] = {
        "item_id": str(item.id),
        "container_id": str(item.container_id),
        "name": item.name,
        "domain": item.domain,
        "template_id": str(item.template_id) if item.template_id else None,
        "precision_level": item.precision_level,
        "quantity": str(item.quantity),
        "unit": item.unit,
        "status": item.status,
        "tags": item.tags,
        "item_metadata": item.item_metadata,
    }
    if extra_event_payload:
        event_payload.update(extra_event_payload)

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="ITEM_CREATED",
        payload=event_payload,
    )
    return item


def create_items_batch(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    container_id: uuid.UUID,
    items: list[ItemCreate],
) -> list[Item]:
    """
    Atomically creates multiple Items in a space-validated Container and emits one ITEM_CREATED per item.
    Flushes without committing.
    """
    container = session.execute(
        select(Container).where(
            Container.id == container_id,
            Container.space_id == space_id,
        )
    ).scalar_one_or_none()
    if not container:
        raise InventoryNotFoundError("Container not found in this space")

    for idx, item_payload in enumerate(items):
        if item_payload.container_id is not None and item_payload.container_id != container_id:
            raise InventoryValidationError(
                f"Mismatched container_id in item at index {idx} and route parameter"
            )

    template_ids = {p.template_id for p in items if p.template_id is not None}
    tpl_map: dict[uuid.UUID, ItemTemplate] = {}
    if template_ids:
        tpl_rows = session.execute(
            select(ItemTemplate).where(
                ItemTemplate.space_id == space_id,
                ItemTemplate.id.in_(template_ids),
            )
        ).scalars().all()
        tpl_map = {t.id: t for t in tpl_rows}
        if len(tpl_map) != len(template_ids):
            raise InventoryValidationError(
                "One or more template_id values not found in this space",
                error_code="ERR_TEMPLATE_NOT_FOUND",
            )

    created_items: list[Item] = []
    for item_payload in items:
        tpl = tpl_map.get(item_payload.template_id) if item_payload.template_id else None
        resolved_domain = item_payload.domain or (tpl.domain if tpl else "ASSET")
        meta = dict(item_payload.item_metadata)
        if resolved_domain == "FOOD" and "ingredient_key" not in meta:
            meta["ingredient_key"] = (
                tpl.name.strip().lower() if tpl else item_payload.name.strip().lower()
            )
        item = Item(
            id=uuid.uuid4(),
            space_id=space_id,
            container_id=container_id,
            name=item_payload.name,
            domain=resolved_domain,
            template_id=item_payload.template_id,
            precision_level=item_payload.precision_level,
            quantity=_quantize_qty(item_payload.quantity),
            unit=item_payload.unit,
            status=item_payload.status,
            tags=list(item_payload.tags),
            item_metadata=meta,
        )
        session.add(item)
        created_items.append(item)

    session.flush()

    for item in created_items:
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="ITEM_CREATED",
            payload={
                "item_id": str(item.id),
                "container_id": str(item.container_id),
                "name": item.name,
                "domain": item.domain,
                "template_id": str(item.template_id) if item.template_id else None,
                "precision_level": item.precision_level,
                "quantity": str(item.quantity),
                "unit": item.unit,
                "status": item.status,
                "tags": item.tags,
                "item_metadata": item.item_metadata,
                "batch": True,
            },
        )

    return created_items


def update_item(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    patch_data: ItemUpdate,
    trigger_restock: bool = True,
) -> Item:
    """
    Updates an Item in space_id, emits ITEM_MOVED or ITEM_UPDATED, and optionally checks restock thresholds.
    Flushes without committing.
    """
    item_stmt = select(Item).where(
        Item.id == item_id,
        Item.space_id == space_id,
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        item_stmt = item_stmt.with_for_update()
    item = session.execute(item_stmt).scalar_one_or_none()
    if not item:
        raise InventoryNotFoundError("Item not found in this space")

    updates = patch_data.model_dump(exclude_unset=True)
    if not updates:
        return item

    is_moved = False
    old_container_id = item.container_id
    old_qty = _quantize_qty(item.quantity if item.quantity is not None else Decimal("0.00"))
    old_status = item.status

    if "container_id" in updates:
        new_container_id = updates["container_id"]
        if new_container_id is None:
            raise InventoryValidationError(
                "container_id cannot be null",
                error_code="ERR_NULL_CONTAINER",
            )
        if new_container_id != old_container_id:
            target_container = session.execute(
                select(Container).where(
                    Container.id == new_container_id,
                    Container.space_id == space_id,
                )
            ).scalar_one_or_none()
            if not target_container:
                raise InventoryValidationError(
                    "Target container not found in this space",
                    error_code="ERR_TARGET_NOT_FOUND",
                )
            item.container_id = new_container_id
            is_moved = True

    non_nullable_item_fields = ("name", "domain", "precision_level", "quantity", "unit", "status", "tags", "item_metadata")
    for nf in non_nullable_item_fields:
        if nf in updates and updates[nf] is None:
            raise InventoryValidationError(f"Field '{nf}' cannot be null")

    if "name" in updates:
        item.name = updates["name"]
    if "domain" in updates and updates["domain"] is not None:
        item.domain = updates["domain"]
    if "template_id" in updates:
        new_tid = updates["template_id"]
        if new_tid is not None:
            tpl_exists = session.execute(
                select(ItemTemplate.id).where(
                    ItemTemplate.id == new_tid,
                    ItemTemplate.space_id == space_id,
                )
            ).scalar_one_or_none()
            if not tpl_exists:
                raise InventoryValidationError(
                    "Template not found in this space",
                    error_code="ERR_TEMPLATE_NOT_FOUND",
                )
        item.template_id = new_tid
    if "precision_level" in updates and updates["precision_level"] is not None:
        item.precision_level = updates["precision_level"]
    if "quantity" in updates:
        item.quantity = _quantize_qty(updates["quantity"])
    if "unit" in updates:
        item.unit = updates["unit"]
    if "status" in updates:
        item.status = updates["status"]
    if "tags" in updates:
        item.tags = list(updates["tags"])
    if "item_metadata" in updates:
        item.item_metadata = dict(updates["item_metadata"])

    serialized_updates = {
        k: str(v) if isinstance(v, (uuid.UUID, Decimal)) else v
        for k, v in updates.items()
    }

    session.flush()

    if is_moved:
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="ITEM_MOVED",
            payload={
                "item_id": str(item.id),
                "old_container_id": str(old_container_id),
                "new_container_id": str(item.container_id),
                "updates": serialized_updates,
            },
        )
    else:
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="ITEM_UPDATED",
            payload={
                "item_id": str(item.id),
                "updates": serialized_updates,
            },
        )

    new_qty = _quantize_qty(item.quantity if item.quantity is not None else Decimal("0.00"))
    became_depleted_or_lowered = (new_qty < old_qty) or (
        item.status == "CONSUMED" and old_status != "CONSUMED"
    )
    if trigger_restock and became_depleted_or_lowered:
        _maybe_trigger_restock(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            item=item,
            source="LOW_STOCK",
        )

    return item


def receive_stock_into_item(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    added_quantity: Decimal,
    added_unit: str,
    purchase_price: Decimal | None = None,
    currency: str = "NOK",
    procurement_item_id: uuid.UUID | None = None,
    trip_id: uuid.UUID | None = None,
) -> tuple[Item, Decimal, bool]:
    """
    Adds purchased stock into an existing Item using unit normalization where compatible.
    Reactivates CONSUMED items to AVAILABLE when new quantity > 0 and records optional last purchase price.
    Returns (item, added_in_item_unit, unit_converted).
    """
    item_stmt = select(Item).where(
        Item.id == item_id,
        Item.space_id == space_id,
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        item_stmt = item_stmt.with_for_update()
    item = session.execute(item_stmt).scalar_one_or_none()
    if not item:
        raise InventoryNotFoundError("Item not found in this space")

    raw_added = _quantize_qty(added_quantity)
    if normalize_unit_key(added_unit) == normalize_unit_key(item.unit):
        converted = raw_added
        unit_converted = False
    else:
        converted = convert_quantity(raw_added, added_unit, item.unit)
        if converted is None:
            raise InventoryValidationError(
                f"Cannot convert unit '{added_unit}' into item unit '{item.unit}'"
            )
        unit_converted = True
    delta = converted

    old_qty = _quantize_qty(item.quantity if item.quantity is not None else Decimal("0.00"))
    new_qty = (old_qty + delta).quantize(Decimal("0.01"))
    old_status = item.status
    item.quantity = new_qty

    if new_qty > Decimal("0.00") and item.status == "CONSUMED":
        item.status = "AVAILABLE"

    updates_payload: dict[str, Any] = {"quantity": str(new_qty)}
    if item.status != old_status:
        updates_payload["status"] = item.status

    if purchase_price is not None:
        meta = dict(item.item_metadata or {})
        meta["last_purchase_price"] = str(_quantize_qty(purchase_price))
        meta["last_purchase_currency"] = (currency or "NOK").strip().upper()
        item.item_metadata = meta
        updates_payload["last_purchase_price"] = meta["last_purchase_price"]
        updates_payload["last_purchase_currency"] = meta["last_purchase_currency"]

    session.flush()

    event_payload: dict[str, Any] = {
        "item_id": str(item.id),
        "updates": updates_payload,
        "reason": "procurement_received",
        "added_quantity": str(delta),
        "added_unit": item.unit if unit_converted else added_unit,
        "unit_converted": unit_converted,
    }
    if procurement_item_id is not None:
        event_payload["procurement_item_id"] = str(procurement_item_id)
    if trip_id is not None:
        event_payload["trip_id"] = str(trip_id)

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="ITEM_UPDATED",
        payload=event_payload,
    )

    return item, delta, unit_converted
