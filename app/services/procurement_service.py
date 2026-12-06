from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.inventory import Container, Item, ItemTemplate
from app.models.procurement import (
    ACTIVE_PROCUREMENT_STATUSES,
    ProcurementItem,
    ShoppingTrip,
)
from app.schemas.inventory import ItemCreate
from app.schemas.procurement import (
    CompleteTripRequest,
    CompleteTripResponse,
    ProcurementItemCreate,
    ProcurementItemOut,
    ProcurementItemUpdate,
    ProcurementListOut,
    ProcurementSummaryOut,
    ReceiveProcurementItemRequest,
    ShoppingTripOut,
)
from app.services.event_service import emit_event
from app.services.inventory_service import create_item as inv_create_item
from app.services.inventory_service import receive_stock_into_item


class ProcurementNotFoundError(LookupError):
    """Raised when a procurement item or shopping trip is not found in the active space (404)."""


class ProcurementValidationError(ValueError):
    """Raised when procurement validation fails (400)."""


def _parse_restock_threshold(item: Item) -> Decimal | None:
    meta = item.item_metadata or {}
    if not isinstance(meta, dict) or "restock_threshold" not in meta:
        return None
    raw = meta.get("restock_threshold")
    if raw is None or raw == "":
        return None
    try:
        dec = Decimal(str(raw))
        if not dec.is_finite() or dec < 0:
            return None
        return dec.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _build_container_map(session: Session, space_id: uuid.UUID) -> dict[uuid.UUID, Container]:
    containers = session.execute(
        select(Container).where(Container.space_id == space_id)
    ).scalars().all()
    return {c.id: c for c in containers}


def _resolve_container_path(
    container_id: uuid.UUID | None,
    container_map: dict[uuid.UUID, Container],
) -> tuple[str | None, str | None]:
    if not container_id or container_id not in container_map:
        return None, None
    curr = container_map[container_id]
    direct_name = curr.name
    chain: list[str] = []
    visited: set[uuid.UUID] = set()
    ptr: Container | None = curr
    while ptr and ptr.id not in visited:
        visited.add(ptr.id)
        chain.append(ptr.name)
        ptr = container_map.get(ptr.parent_id) if ptr.parent_id else None
    chain.reverse()
    return " > ".join(chain), direct_name


def _validate_space_links(
    session: Session,
    space_id: uuid.UUID,
    linked_item_id: uuid.UUID | None = None,
    preferred_container_id: uuid.UUID | None = None,
    template_id: uuid.UUID | None = None,
) -> tuple[Item | None, Container | None]:
    linked_item: Item | None = None
    preferred_container: Container | None = None

    if linked_item_id is not None:
        linked_item = session.execute(
            select(Item).where(Item.id == linked_item_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if not linked_item:
            raise ProcurementValidationError(f"Linked item '{linked_item_id}' not found in space")

    if preferred_container_id is not None:
        preferred_container = session.execute(
            select(Container).where(Container.id == preferred_container_id, Container.space_id == space_id)
        ).scalar_one_or_none()
        if not preferred_container:
            raise ProcurementValidationError(f"Preferred container '{preferred_container_id}' not found in space")

    if template_id is not None:
        tpl = session.execute(
            select(ItemTemplate.id).where(ItemTemplate.id == template_id, ItemTemplate.space_id == space_id)
        ).scalar_one_or_none()
        if not tpl:
            raise ProcurementValidationError(f"Template '{template_id}' not found in space")

    return linked_item, preferred_container


def _enrich_procurement_items(
    session: Session,
    space_id: uuid.UUID,
    rows: list[ProcurementItem],
) -> list[ProcurementItemOut]:
    if not rows:
        return []
    container_map = _build_container_map(session, space_id)
    item_ids = {r.linked_item_id for r in rows if r.linked_item_id is not None}
    item_map: dict[uuid.UUID, Item] = {}
    if item_ids:
        linked_rows = session.execute(
            select(Item).where(Item.space_id == space_id, Item.id.in_(item_ids))
        ).scalars().all()
        item_map = {it.id: it for it in linked_rows}

    result: list[ProcurementItemOut] = []
    for row in rows:
        linked = item_map.get(row.linked_item_id) if row.linked_item_id else None
        resolved_container_id = row.preferred_container_id or (linked.container_id if linked else None)
        path, cname = _resolve_container_path(resolved_container_id, container_map)
        out = ProcurementItemOut.model_validate(row)
        out.linked_item_name = linked.name if linked else None
        out.linked_item_quantity = (
            Decimal(str(linked.quantity)).quantize(Decimal("0.01"))
            if linked and linked.quantity is not None
            else None
        )
        out.linked_item_unit = linked.unit if linked else None
        out.linked_item_status = linked.status if linked else None
        out.preferred_container_name = cname
        out.preferred_container_path = path
        result.append(out)
    return result


def maybe_create_restock_suggestion(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item: Item,
    source: str = "TASK_RESTOCK",
    source_task_instance_id: uuid.UUID | None = None,
) -> ProcurementItem | None:
    """
    Idempotently creates a SUGGESTED ProcurementItem when an Item reaches 0 / CONSUMED
    or falls at/below its configured item_metadata['restock_threshold'].
    For FOOD or templated multi-lot items, evaluates aggregate remaining stock across active
    sibling lots before triggering a suggestion.
    Avoids duplicates if an active line (SUGGESTED, PLANNED, IN_CART) already exists for item.id or template_id.
    """
    # Automated cross-module side-effect: do not create procurement rows when procurement module is disabled
    from app.core.module_registry import is_module_enabled

    if not is_module_enabled(session, space_id, "procurement"):
        return None

    qty = Decimal(str(item.quantity if item.quantity is not None else 0)).quantize(Decimal("0.01"))
    threshold = _parse_restock_threshold(item)

    effective_qty = qty
    is_multi_lot_candidate = (item.domain == "FOOD") or (item.template_id is not None)
    if is_multi_lot_candidate:
        from app.services.food_service import compute_aggregate_ingredient_stock

        ing_key = (
            (item.item_metadata or {}).get("ingredient_key")
            if isinstance(item.item_metadata, dict)
            else None
        ) or (item.name.strip().lower() if item.domain == "FOOD" else None)
        agg_qty, _mixed, _lots = compute_aggregate_ingredient_stock(
            session=session,
            space_id=space_id,
            target_unit=item.unit or "pcs",
            template_id=item.template_id,
            ingredient_key=ing_key,
        )
        effective_qty = agg_qty
        is_depleted = effective_qty <= Decimal("0.00")
    else:
        is_depleted = item.status == "CONSUMED" or effective_qty <= Decimal("0.00")

    is_below_threshold = threshold is not None and effective_qty <= threshold

    if not is_depleted and not is_below_threshold:
        return None

    dup_filters = [ProcurementItem.linked_item_id == item.id]
    if item.template_id is not None:
        dup_filters.append(ProcurementItem.template_id == item.template_id)

    existing = session.execute(
        select(ProcurementItem).where(
            ProcurementItem.space_id == space_id,
            or_(*dup_filters),
            ProcurementItem.status.in_(ACTIVE_PROCUREMENT_STATUSES),
        )
    ).scalars().first()
    if existing is not None:
        return None

    suggestion = ProcurementItem(
        id=uuid.uuid4(),
        space_id=space_id,
        title=item.name,
        status="SUGGESTED",
        source=source,
        domain=item.domain,
        quantity=Decimal("1.00"),
        unit=item.unit or "pcs",
        linked_item_id=item.id,
        template_id=item.template_id,
        preferred_container_id=item.container_id,
        source_task_instance_id=source_task_instance_id,
        currency="NOK",
        created_by=actor_id,
    )
    session.add(suggestion)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="PROCUREMENT_SUGGESTED",
        payload={
            "procurement_item_id": str(suggestion.id),
            "title": suggestion.title,
            "source": suggestion.source,
            "domain": suggestion.domain,
            "linked_item_id": str(item.id),
            "template_id": str(item.template_id) if item.template_id else None,
            "preferred_container_id": str(item.container_id) if item.container_id else None,
            "source_task_instance_id": str(source_task_instance_id) if source_task_instance_id else None,
            "item_quantity": str(effective_qty),
            "restock_threshold": str(threshold) if threshold is not None else None,
        },
    )
    return suggestion


def list_procurement_items(
    session: Session,
    space_id: uuid.UUID,
    status: str | None = None,
    active_only: bool = False,
    category: str | None = None,
    source: str | None = None,
) -> ProcurementListOut:
    # Always compute space-wide summary across all statuses
    all_rows = session.execute(
        select(ProcurementItem).where(ProcurementItem.space_id == space_id)
    ).scalars().all()

    suggested_count = 0
    planned_count = 0
    in_cart_count = 0
    purchased_count = 0
    received_count = 0
    estimated_total = Decimal("0.00")

    for r in all_rows:
        if r.status == "SUGGESTED":
            suggested_count += 1
        elif r.status == "PLANNED":
            planned_count += 1
        elif r.status == "IN_CART":
            in_cart_count += 1
        elif r.status == "PURCHASED":
            purchased_count += 1
        elif r.status == "RECEIVED":
            received_count += 1

        if r.status in ("PLANNED", "IN_CART") and r.estimated_price is not None:
            estimated_total += Decimal(str(r.estimated_price))

    stmt = select(ProcurementItem).where(ProcurementItem.space_id == space_id)
    if status:
        stmt = stmt.where(ProcurementItem.status == status.strip().upper())
    elif active_only:
        stmt = stmt.where(ProcurementItem.status.in_(ACTIVE_PROCUREMENT_STATUSES))

    if category:
        stmt = stmt.where(func.lower(ProcurementItem.category) == category.strip().lower())
    if source:
        stmt = stmt.where(ProcurementItem.source == source.strip().upper())

    stmt = stmt.order_by(ProcurementItem.created_at.desc())
    filtered_rows = list(session.execute(stmt).scalars().all())
    enriched = _enrich_procurement_items(session, space_id, filtered_rows)

    summary = ProcurementSummaryOut(
        suggested_count=suggested_count,
        planned_count=planned_count,
        in_cart_count=in_cart_count,
        purchased_count=purchased_count,
        received_count=received_count,
        estimated_total=estimated_total.quantize(Decimal("0.01")),
        currency="NOK",
    )
    return ProcurementListOut(items=enriched, summary=summary)


def create_procurement_item(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: ProcurementItemCreate,
) -> ProcurementItemOut:
    linked_item, _ = _validate_space_links(
        session=session,
        space_id=space_id,
        linked_item_id=payload.linked_item_id,
        preferred_container_id=payload.preferred_container_id,
        template_id=payload.template_id,
    )

    preferred_cid = payload.preferred_container_id
    if preferred_cid is None and linked_item is not None:
        preferred_cid = linked_item.container_id

    resolved_domain = payload.domain
    if resolved_domain is None and linked_item is not None:
        resolved_domain = linked_item.domain
    elif resolved_domain is None and payload.template_id is not None:
        tpl_row = session.execute(
            select(ItemTemplate).where(ItemTemplate.id == payload.template_id, ItemTemplate.space_id == space_id)
        ).scalar_one_or_none()
        resolved_domain = tpl_row.domain if tpl_row else None

    resolved_tpl_id = payload.template_id or (linked_item.template_id if linked_item else None)

    row = ProcurementItem(
        id=uuid.uuid4(),
        space_id=space_id,
        title=payload.title,
        status=payload.status,
        source=payload.source,
        domain=resolved_domain,
        quantity=Decimal(str(payload.quantity)).quantize(Decimal("0.01")),
        unit=payload.unit,
        category=payload.category.strip() if payload.category and payload.category.strip() else None,
        linked_item_id=payload.linked_item_id,
        template_id=resolved_tpl_id,
        preferred_container_id=preferred_cid,
        estimated_price=payload.estimated_price,
        currency=payload.currency,
        notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
        created_by=actor_id,
    )
    session.add(row)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="PROCUREMENT_ITEM_CREATED",
        payload={
            "procurement_item_id": str(row.id),
            "title": row.title,
            "status": row.status,
            "source": row.source,
            "quantity": str(row.quantity),
            "unit": row.unit,
            "linked_item_id": str(row.linked_item_id) if row.linked_item_id else None,
            "preferred_container_id": str(row.preferred_container_id) if row.preferred_container_id else None,
        },
    )
    return _enrich_procurement_items(session, space_id, [row])[0]


def update_procurement_item(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    patch: ProcurementItemUpdate,
) -> ProcurementItemOut:
    row = session.execute(
        select(ProcurementItem).where(
            ProcurementItem.id == item_id,
            ProcurementItem.space_id == space_id,
        )
    ).scalar_one_or_none()
    if not row:
        raise ProcurementNotFoundError("Procurement item not found in this space")

    updates = patch.model_dump(exclude_unset=True)
    if not updates:
        return _enrich_procurement_items(session, space_id, [row])[0]

    _validate_space_links(
        session=session,
        space_id=space_id,
        linked_item_id=updates.get("linked_item_id"),
        preferred_container_id=updates.get("preferred_container_id"),
        template_id=updates.get("template_id"),
    )

    if "title" in updates and updates["title"] is not None:
        row.title = updates["title"]
    if "status" in updates and updates["status"] is not None:
        if updates["status"] != row.status and row.status in ("RECEIVED", "CANCELLED"):
            raise ProcurementValidationError(
                f"Cannot change status of a {row.status} procurement item"
            )
        row.status = updates["status"]
    if "domain" in updates:
        row.domain = updates["domain"]
    if "quantity" in updates and updates["quantity"] is not None:
        row.quantity = Decimal(str(updates["quantity"])).quantize(Decimal("0.01"))
    if "unit" in updates and updates["unit"] is not None:
        row.unit = updates["unit"]
    if "category" in updates:
        raw_cat = updates["category"]
        row.category = raw_cat.strip() if raw_cat and raw_cat.strip() else None
    if "linked_item_id" in updates:
        row.linked_item_id = updates["linked_item_id"]
    if "template_id" in updates:
        row.template_id = updates["template_id"]
    if "preferred_container_id" in updates:
        row.preferred_container_id = updates["preferred_container_id"]
    if "estimated_price" in updates:
        row.estimated_price = updates["estimated_price"]
    if "actual_price" in updates:
        row.actual_price = updates["actual_price"]
    if "currency" in updates and updates["currency"] is not None:
        row.currency = updates["currency"]
    if "notes" in updates:
        raw_notes = updates["notes"]
        row.notes = raw_notes.strip() if raw_notes and raw_notes.strip() else None

    session.flush()

    serialized_updates = {}
    for k, v in updates.items():
        if k == "notes":
            serialized_updates["has_notes"] = bool(v and str(v).strip())
        else:
            serialized_updates[k] = str(v) if isinstance(v, (uuid.UUID, Decimal)) else v
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="PROCUREMENT_ITEM_UPDATED",
        payload={
            "procurement_item_id": str(row.id),
            "title": row.title,
            "updates": serialized_updates,
        },
    )
    return _enrich_procurement_items(session, space_id, [row])[0]


def _receive_row_into_inventory(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    row: ProcurementItem,
    target_container_id: uuid.UUID | None,
    trip_id: uuid.UUID | None,
    now: datetime,
    expiry_date: str | None = None,
    create_new_lot: bool = False,
) -> bool:
    """
    Attempts to receive a ProcurementItem into an existing linked Item or create a new Item
    in target_container_id. For active FOOD items when create_new_lot=True or a differing
    expiry_date is provided, creates a new sibling lot instead of overwriting lot expiry.
    Returns True if received into inventory, False if left as PURCHASED.
    """
    qty = Decimal(str(row.quantity)).quantize(Decimal("0.01"))
    price = row.actual_price if row.actual_price is not None else row.estimated_price

    if row.linked_item_id is not None:
        existing_item = session.execute(
            select(Item).where(Item.id == row.linked_item_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if existing_item is not None:
            existing_qty = Decimal(str(existing_item.quantity or "0.00"))
            existing_exp = (existing_item.item_metadata or {}).get("expiry_date")
            is_active_food = (
                existing_item.domain == "FOOD"
                and existing_item.status not in ("CONSUMED", "DISPOSED", "LOST", "ARCHIVED", "DAMAGED")
                and existing_qty > Decimal("0.00")
            )
            should_split_lot = is_active_food and (
                create_new_lot or (expiry_date is not None and expiry_date != existing_exp)
            )
            if should_split_lot:
                lot_dest = target_container_id or row.preferred_container_id or existing_item.container_id
                base_meta = dict(existing_item.item_metadata or {})
                base_meta.pop("opened", None)
                base_meta.pop("opened_at", None)
                if expiry_date:
                    base_meta["expiry_date"] = expiry_date
                if price is not None:
                    base_meta["last_purchase_price"] = str(Decimal(str(price)).quantize(Decimal("0.01")))
                    base_meta["last_purchase_currency"] = row.currency
                new_lot = inv_create_item(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    container_id=lot_dest,
                    payload=ItemCreate(
                        name=row.title,
                        domain="FOOD",
                        template_id=existing_item.template_id or row.template_id,
                        precision_level="CONFIRMED",
                        quantity=qty,
                        unit=row.unit,
                        status="AVAILABLE",
                        tags=list(existing_item.tags or []),
                        item_metadata=base_meta,
                    ),
                    extra_event_payload={
                        "reason": "procurement_new_food_lot",
                        "procurement_item_id": str(row.id),
                        "trip_id": str(trip_id) if trip_id else None,
                    },
                )
                row.linked_item_id = new_lot.id
                row.preferred_container_id = lot_dest
                row.status = "RECEIVED"
                row.received_at = now
                return True

            receive_stock_into_item(
                session=session,
                space_id=space_id,
                actor_id=actor_id,
                item_id=existing_item.id,
                added_quantity=qty,
                added_unit=row.unit,
                purchase_price=price,
                currency=row.currency,
                procurement_item_id=row.id,
                trip_id=trip_id,
            )
            if expiry_date:
                meta = dict(existing_item.item_metadata or {})
                meta["expiry_date"] = expiry_date
                existing_item.item_metadata = meta
                session.flush()
            row.status = "RECEIVED"
            row.received_at = now
            return True

    resolved_container_id = target_container_id or row.preferred_container_id
    if resolved_container_id is not None:
        tpl: ItemTemplate | None = None
        if row.template_id is not None:
            tpl = session.execute(
                select(ItemTemplate).where(ItemTemplate.id == row.template_id, ItemTemplate.space_id == space_id)
            ).scalar_one_or_none()
        metadata: dict[str, Any] = dict(tpl.default_metadata or {}) if tpl else {}
        if expiry_date:
            metadata["expiry_date"] = expiry_date
        if price is not None:
            metadata["last_purchase_price"] = str(Decimal(str(price)).quantize(Decimal("0.01")))
            metadata["last_purchase_currency"] = row.currency
        tags = list(tpl.default_tags or []) if tpl else ([row.category.lower()] if row.category else [])
        resolved_domain = row.domain or (tpl.domain if tpl else "ASSET")
        created_item = inv_create_item(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            container_id=resolved_container_id,
            payload=ItemCreate(
                name=row.title,
                domain=resolved_domain,
                template_id=row.template_id,
                quantity=qty,
                unit=row.unit,
                status="AVAILABLE",
                tags=tags,
                item_metadata=metadata,
            ),
            extra_event_payload={
                "reason": "procurement_received",
                "procurement_item_id": str(row.id),
                "trip_id": str(trip_id) if trip_id else None,
            },
        )
        row.linked_item_id = created_item.id
        row.preferred_container_id = resolved_container_id
        row.status = "RECEIVED"
        row.received_at = now
        return True

    return False


def complete_shopping_trip(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: CompleteTripRequest,
) -> CompleteTripResponse:
    now = datetime.now(timezone.utc)

    if payload.default_container_id is not None:
        _validate_space_links(
            session=session,
            space_id=space_id,
            preferred_container_id=payload.default_container_id,
        )

    override_map = {ov.procurement_item_id: ov for ov in payload.item_overrides}
    for ov in payload.item_overrides:
        if ov.target_container_id is not None:
            _validate_space_links(
                session=session,
                space_id=space_id,
                preferred_container_id=ov.target_container_id,
            )

    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"

    if payload.item_ids is not None:
        if not payload.item_ids:
            raise ProcurementValidationError("item_ids cannot be empty when explicitly provided")
        target_stmt = (
            select(ProcurementItem)
            .where(
                ProcurementItem.space_id == space_id,
                ProcurementItem.id.in_(payload.item_ids),
                ProcurementItem.status.in_(ACTIVE_PROCUREMENT_STATUSES),
            )
            .order_by(ProcurementItem.id.asc())
        )
        if is_pg:
            target_stmt = target_stmt.with_for_update()
        target_rows = list(session.execute(target_stmt).scalars().all())
        if len(target_rows) != len(set(payload.item_ids)):
            raise ProcurementValidationError("One or more specified items were not found or are not active")
    else:
        target_stmt = (
            select(ProcurementItem)
            .where(
                ProcurementItem.space_id == space_id,
                ProcurementItem.status == "IN_CART",
            )
            .order_by(ProcurementItem.id.asc())
        )
        if is_pg:
            target_stmt = target_stmt.with_for_update()
        target_rows = list(session.execute(target_stmt).scalars().all())

    if not target_rows:
        raise ProcurementValidationError("No checked items in cart to complete")

    trip = ShoppingTrip(
        id=uuid.uuid4(),
        space_id=space_id,
        store_name=payload.store_name.strip() if payload.store_name and payload.store_name.strip() else None,
        total_actual_price=payload.total_actual_price,
        currency=payload.currency,
        notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
        completed_by=actor_id,
        completed_at=now,
    )
    session.add(trip)
    session.flush()

    received_count = 0
    pending_receive_count = 0

    for row in target_rows:
        ov = override_map.get(row.id)
        if ov is not None:
            if ov.quantity is not None:
                row.quantity = Decimal(str(ov.quantity)).quantize(Decimal("0.01"))
            if ov.actual_price is not None:
                row.actual_price = ov.actual_price
            if ov.target_container_id is not None:
                row.preferred_container_id = ov.target_container_id

        row.trip_id = trip.id
        row.purchased_at = now

        if payload.auto_receive:
            from app.core.module_registry import is_module_enabled, module_for_item_domain

            target_mod = module_for_item_domain(row.domain)
            if is_module_enabled(session, space_id, target_mod):
                dest_cid = (
                    (ov.target_container_id if ov else None)
                    or row.preferred_container_id
                    or payload.default_container_id
                )
                received = _receive_row_into_inventory(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    row=row,
                    target_container_id=dest_cid,
                    trip_id=trip.id,
                    now=now,
                    expiry_date=ov.expiry_date if ov else None,
                    create_new_lot=bool(ov.create_new_lot) if ov else False,
                )
            else:
                received = False
            if received:
                received_count += 1
            else:
                row.status = "PURCHASED"
                pending_receive_count += 1
        else:
            row.status = "PURCHASED"
            pending_receive_count += 1

    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="SHOPPING_TRIP_COMPLETED",
        payload={
            "trip_id": str(trip.id),
            "store_name": trip.store_name,
            "total_actual_price": str(trip.total_actual_price) if trip.total_actual_price is not None else None,
            "currency": trip.currency,
            "purchased_count": len(target_rows),
            "received_count": received_count,
            "pending_receive_count": pending_receive_count,
            "item_titles": [r.title for r in target_rows],
        },
    )

    trip_out = ShoppingTripOut.model_validate(trip)
    trip_out.item_count = len(target_rows)
    enriched_items = _enrich_procurement_items(session, space_id, target_rows)

    return CompleteTripResponse(
        trip=trip_out,
        items=enriched_items,
        purchased_count=len(target_rows),
        received_count=received_count,
        pending_receive_count=pending_receive_count,
    )


def receive_procurement_item(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: ReceiveProcurementItemRequest,
) -> ProcurementItemOut:
    from sqlalchemy import update

    now = datetime.now(timezone.utc)
    bind = session.get_bind()
    row_stmt = select(ProcurementItem).where(
        ProcurementItem.id == item_id,
        ProcurementItem.space_id == space_id,
    )
    if bind is not None and bind.dialect.name == "postgresql":
        row_stmt = row_stmt.with_for_update()
    row = session.execute(row_stmt).scalar_one_or_none()
    if not row:
        raise ProcurementNotFoundError("Procurement item not found in this space")

    if row.status in ("RECEIVED", "CANCELLED"):
        raise ProcurementValidationError(f"Cannot receive item with status '{row.status}'")

    # DISC-006 / OD-22: Enforce target domain module is enabled before receiving into inventory
    # Use pure service-layer check (no flask.g dependency so background threads / CLI work cleanly)
    from app.core.module_registry import ModuleDisabledError, is_module_enabled, module_for_item_domain

    target_mod = module_for_item_domain(row.domain)
    if not is_module_enabled(session, space_id, target_mod):
        raise ModuleDisabledError(space_id, target_mod)

    if payload.container_id is not None:
        _validate_space_links(
            session=session,
            space_id=space_id,
            preferred_container_id=payload.container_id,
        )

    # BUG-008: Atomic conditional claim prevents duplicate stock lots under concurrent receipt
    claim_res = session.execute(
        update(ProcurementItem)
        .where(
            ProcurementItem.id == item_id,
            ProcurementItem.space_id == space_id,
            ProcurementItem.status.notin_(("RECEIVED", "CANCELLED")),
        )
        .values(
            status="RECEIVED",
            purchased_at=row.purchased_at or now,
        )
    )
    if claim_res.rowcount != 1:
        raise ProcurementValidationError(f"Procurement item '{item_id}' was already received or cancelled concurrently")
    session.refresh(row)

    if payload.quantity is not None:
        row.quantity = Decimal(str(payload.quantity)).quantize(Decimal("0.01"))
    if payload.actual_price is not None:
        row.actual_price = payload.actual_price
    if payload.currency is not None:
        row.currency = payload.currency

    target_container_id = payload.container_id or row.preferred_container_id
    received = _receive_row_into_inventory(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        row=row,
        target_container_id=target_container_id,
        trip_id=row.trip_id,
        now=now,
        expiry_date=payload.expiry_date,
        create_new_lot=payload.create_new_lot,
    )
    if not received:
        raise ProcurementValidationError(
            "A target container_id or linked_item_id is required to receive this item into inventory"
        )

    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="PROCUREMENT_ITEM_RECEIVED",
        payload={
            "procurement_item_id": str(row.id),
            "title": row.title,
            "linked_item_id": str(row.linked_item_id) if row.linked_item_id else None,
            "container_id": str(row.preferred_container_id) if row.preferred_container_id else None,
            "quantity": str(row.quantity),
            "unit": row.unit,
        },
    )
    return _enrich_procurement_items(session, space_id, [row])[0]


def list_shopping_trips(
    session: Session,
    space_id: uuid.UUID,
    limit: int = 20,
) -> list[ShoppingTripOut]:
    trips = session.execute(
        select(ShoppingTrip)
        .where(ShoppingTrip.space_id == space_id)
        .order_by(ShoppingTrip.completed_at.desc())
        .limit(limit)
    ).scalars().all()

    if not trips:
        return []

    trip_ids = [t.id for t in trips]
    counts_rows = session.execute(
        select(ProcurementItem.trip_id, func.count(ProcurementItem.id))
        .where(
            ProcurementItem.space_id == space_id,
            ProcurementItem.trip_id.in_(trip_ids),
        )
        .group_by(ProcurementItem.trip_id)
    ).all()
    counts_map = {tid: cnt for tid, cnt in counts_rows}

    result: list[ShoppingTripOut] = []
    for t in trips:
        out = ShoppingTripOut.model_validate(t)
        out.item_count = int(counts_map.get(t.id, 0))
        result.append(out)
    return result
