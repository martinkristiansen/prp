from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.events import Event
from app.models.inventory import Container, Item, ItemTemplate
from app.schemas.food import (
    FoodConsumeLotChangeOut,
    FoodConsumeRequest,
    FoodConsumeResponseOut,
    FoodIngredientGroupOut,
    FoodLocationGroupOut,
    FoodLotOut,
    FoodOpenRequest,
    FoodOverviewOut,
    FoodOverviewSummaryOut,
    FoodPrecisionUpdateRequest,
    FoodWasteRequest,
)
from app.services.event_service import emit_event
from app.services.media_service import build_primary_media_maps
from app.services.lifecycle_service import (
    INACTIVE_ALERT_STATUSES,
    classify_days_severity,
    parse_iso_date,
)
from app.services.procurement_service import _build_container_map, _resolve_container_path
from app.services.unit_service import convert_quantity, normalize_unit_key

KITCHEN_CONTAINER_NAMES = {
    "kjøkken",
    "kjøleskap",
    "fryser",
    "tørrvareskap",
    "matbod",
    "spiskammers",
    "kitchen",
    "fridge",
    "freezer",
    "pantry",
}


class FoodNotFoundError(LookupError):
    """Raised when a food item is not found in the active space (404)."""


class FoodValidationError(ValueError):
    """Raised when a food operation violates domain rules (400)."""


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_ingredient_key(
    item: Item,
    template_map: dict[uuid.UUID, ItemTemplate] | None = None,
) -> str:
    meta = item.item_metadata if isinstance(item.item_metadata, dict) else {}
    raw_key = meta.get("ingredient_key")
    if isinstance(raw_key, str) and raw_key.strip():
        return raw_key.strip().lower()
    if item.template_id and template_map and item.template_id in template_map:
        tpl = template_map[item.template_id]
        tpl_meta = tpl.default_metadata if isinstance(tpl.default_metadata, dict) else {}
        tpl_key = tpl_meta.get("ingredient_key")
        if isinstance(tpl_key, str) and tpl_key.strip():
            return tpl_key.strip().lower()
        return tpl.name.strip().lower()
    return (item.name or "").strip().lower()


def resolve_allergen_state(meta: dict[str, Any] | None) -> tuple[str, list[str]]:
    """
    Hard Allergen Safety Invariant:
    Unknown/unverified allergen data MUST NEVER be reported as safe or verified-free.
    """
    if not isinstance(meta, dict):
        return "UNKNOWN", []

    raw_allergens = meta.get("allergens") or []
    allergens: list[str] = []
    seen: set[str] = set()
    if isinstance(raw_allergens, list):
        for entry in raw_allergens:
            cleaned = str(entry).strip().lower()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                allergens.append(cleaned)

    verified = meta.get("allergens_verified") is True
    if verified:
        if allergens:
            return "VERIFIED_CONTAINS", allergens
        return "VERIFIED_NONE", []
    if allergens:
        return "DECLARED_UNVERIFIED", allergens
    return "UNKNOWN", []


def fefo_sort_key(item: Item) -> tuple[bool, date, datetime, str]:
    meta = item.item_metadata if isinstance(item.item_metadata, dict) else {}
    is_opened = bool(meta.get("opened"))
    exp_date = parse_iso_date(meta.get("expiry_date")) or date.max
    return (not is_opened, exp_date, _ensure_utc(item.created_at), str(item.id))


def _load_template_map(session: Session, space_id: uuid.UUID) -> dict[uuid.UUID, ItemTemplate]:
    rows = session.execute(
        select(ItemTemplate).where(ItemTemplate.space_id == space_id)
    ).scalars().all()
    return {t.id: t for t in rows}


def compute_aggregate_ingredient_stock(
    session: Session,
    space_id: uuid.UUID,
    target_unit: str,
    template_id: uuid.UUID | None = None,
    ingredient_key: str | None = None,
) -> tuple[Decimal, bool, list[Item]]:
    """
    Computes aggregate active quantity across sibling lots matching template_id or canonical ingredient_key.
    Returns (total_quantity_in_target_unit, has_mixed_units, matched_active_lots_sorted_fefo).
    """
    template_map = _load_template_map(session, space_id)
    norm_key = ingredient_key.strip().lower() if ingredient_key else None
    if not norm_key and template_id and template_id in template_map:
        tpl = template_map[template_id]
        tpl_meta = tpl.default_metadata if isinstance(tpl.default_metadata, dict) else {}
        raw_k = tpl_meta.get("ingredient_key")
        norm_key = raw_k.strip().lower() if isinstance(raw_k, str) and raw_k.strip() else tpl.name.strip().lower()

    active_items = list(
        session.execute(
            select(Item).where(
                Item.space_id == space_id,
                Item.status.notin_(INACTIVE_ALERT_STATUSES),
            )
        )
        .scalars()
        .all()
    )

    matched: list[Item] = []
    for it in active_items:
        if template_id is not None and it.template_id == template_id:
            matched.append(it)
            continue
        if norm_key and it.domain == "FOOD":
            if resolve_ingredient_key(it, template_map) == norm_key:
                matched.append(it)

    matched.sort(key=fefo_sort_key)

    total = Decimal("0.00")
    mixed = False
    norm_target = normalize_unit_key(target_unit or "pcs")
    for it in matched:
        qty = Decimal(str(it.quantity if it.quantity is not None else "0.00")).quantize(Decimal("0.01"))
        if normalize_unit_key(it.unit) == norm_target:
            total += qty
        else:
            conv = convert_quantity(qty, it.unit, target_unit)
            if conv is not None:
                total += conv
            else:
                mixed = True

    return total.quantize(Decimal("0.01")), mixed, matched


def _to_food_lot_out(
    item: Item,
    container_map: dict[uuid.UUID, Container],
    template_map: dict[uuid.UUID, ItemTemplate],
    ref_today: date,
) -> FoodLotOut:
    meta = item.item_metadata if isinstance(item.item_metadata, dict) else {}
    cpath, cname = _resolve_container_path(item.container_id, container_map)
    ing_key = resolve_ingredient_key(item, template_map)
    allergen_state, allergens = resolve_allergen_state(meta)

    exp_date_obj = parse_iso_date(meta.get("expiry_date"))
    exp_str = exp_date_obj.isoformat() if exp_date_obj else None
    exp_kind = str(meta.get("expiry_kind") or "BEST_BEFORE").strip().upper() if exp_str else None
    days_rem = (exp_date_obj - ref_today).days if exp_date_obj else None
    if days_rem is not None:
        severity = classify_days_severity(days_rem, "FOOD") if days_rem <= 7 else "OK"
    else:
        severity = None

    est_pct_raw = meta.get("estimated_percent")
    est_pct: int | None = None
    if est_pct_raw is not None and est_pct_raw != "":
        try:
            est_pct = int(round(float(est_pct_raw)))
        except (TypeError, ValueError):
            est_pct = None

    opened_at_obj = parse_iso_date(meta.get("opened_at"))
    is_opened = bool(meta.get("opened"))
    if is_opened and severity in (None, "OK") and opened_at_obj is not None:
        if (ref_today - opened_at_obj).days >= 4:
            severity = "CRITICAL"

    return FoodLotOut(
        id=item.id,
        space_id=item.space_id,
        container_id=item.container_id,
        container_name=cname or "Ukjent",
        container_path=cpath or "Ukjent plassering",
        name=item.name,
        domain=item.domain,
        template_id=item.template_id,
        ingredient_key=ing_key,
        precision_level=item.precision_level or "CONFIRMED",
        quantity=Decimal(str(item.quantity if item.quantity is not None else "0.00")).quantize(Decimal("0.01")),
        unit=item.unit or "pcs",
        status=item.status,
        tags=list(item.tags or []),
        item_metadata=dict(meta),
        expiry_date=exp_str,
        expiry_kind=exp_kind,
        days_remaining=days_rem,
        expiry_severity=severity,
        opened=is_opened,
        opened_at=opened_at_obj.isoformat() if opened_at_obj else None,
        perishable=bool(meta.get("perishable", True)),
        estimated_percent=est_pct,
        food_category=str(meta.get("food_category")).strip() if meta.get("food_category") else None,
        allergen_state=allergen_state,
        allergens=allergens,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _worst_severity(severities: list[str | None]) -> str | None:
    rank = {"OVERDUE": 0, "CRITICAL": 1, "UPCOMING": 2, "OK": 3}
    valid = [s for s in severities if s in rank]
    if not valid:
        return None
    return min(valid, key=lambda s: rank[s])


def _merge_allergen_states(lots: list[FoodLotOut]) -> tuple[str, list[str]]:
    all_allergens: list[str] = []
    seen: set[str] = set()
    for lot in lots:
        for a in lot.allergens:
            if a not in seen:
                seen.add(a)
                all_allergens.append(a)

    states = {lot.allergen_state for lot in lots}
    if "UNKNOWN" in states:
        return ("DECLARED_UNVERIFIED" if all_allergens else "UNKNOWN"), all_allergens
    if "DECLARED_UNVERIFIED" in states:
        return "DECLARED_UNVERIFIED", all_allergens
    if all_allergens:
        return "VERIFIED_CONTAINS", all_allergens
    if lots and all(lot.allergen_state == "VERIFIED_NONE" for lot in lots):
        return "VERIFIED_NONE", []
    return "UNKNOWN", all_allergens


def get_food_overview(
    session: Session,
    space_id: uuid.UUID,
    q: str | None = None,
    location_id: uuid.UUID | None = None,
    category: str | None = None,
    include_inactive: bool = False,
    today: date | None = None,
) -> FoodOverviewOut:
    ref_today = today or date.today()
    container_map = _build_container_map(session, space_id)
    template_map = _load_template_map(session, space_id)

    stmt = select(Item).where(Item.space_id == space_id, Item.domain == "FOOD")
    if not include_inactive:
        stmt = stmt.where(Item.status.notin_(INACTIVE_ALERT_STATUSES))
    if location_id is not None:
        stmt = stmt.where(Item.container_id == location_id)

    raw_items = list(session.execute(stmt).scalars().all())
    raw_items.sort(key=fefo_sort_key)

    lot_outs = [_to_food_lot_out(it, container_map, template_map, ref_today) for it in raw_items]
    item_media_map = build_primary_media_maps(
        session, space_id, item_ids=[lot.id for lot in lot_outs]
    )["items"]
    for lot in lot_outs:
        info = item_media_map.get(lot.id)
        if info:
            lot.primary_media_id = info["primary_media_id"]
            lot.thumbnail_url = info["thumbnail_url"]
            lot.image_url = info["image_url"]
            lot.primary_media_origin = info.get("primary_media_origin")

    if q and q.strip():
        needle = q.strip().lower()
        lot_outs = [
            lot
            for lot in lot_outs
            if needle in lot.name.lower()
            or needle in lot.ingredient_key.lower()
            or needle in lot.container_name.lower()
            or any(needle in t.lower() for t in lot.tags)
        ]

    if category and category.strip():
        cat_lower = category.strip().lower()
        lot_outs = [
            lot
            for lot in lot_outs
            if (lot.food_category or "").lower() == cat_lower
        ]

    # Build ingredient groups (multi-lot rollup)
    groups_map: dict[str, list[FoodLotOut]] = {}
    for lot in lot_outs:
        groups_map.setdefault(lot.ingredient_key, []).append(lot)

    ingredient_groups: list[FoodIngredientGroupOut] = []
    for ing_key, lots in groups_map.items():
        first = lots[0]
        canonical_unit = first.unit
        total_qty = Decimal("0.00")
        mixed = False
        for l in lots:
            if normalize_unit_key(l.unit) == normalize_unit_key(canonical_unit):
                total_qty += l.quantity
            else:
                conv = convert_quantity(l.quantity, l.unit, canonical_unit)
                if conv is not None:
                    total_qty += conv
                else:
                    mixed = True

        exp_dates = [l.expiry_date for l in lots if l.expiry_date]
        earliest_exp = min(exp_dates) if exp_dates else None
        days_list = [l.days_remaining for l in lots if l.days_remaining is not None]
        min_days = min(days_list) if days_list else None
        merged_allergen_state, merged_allergens = _merge_allergen_states(lots)
        precisions: list[str] = []
        for l in lots:
            if l.precision_level not in precisions:
                precisions.append(l.precision_level)

        display_name = (
            template_map[first.template_id].name
            if first.template_id and first.template_id in template_map
            else first.name
        )

        ingredient_groups.append(
            FoodIngredientGroupOut(
                ingredient_key=ing_key,
                display_name=display_name,
                template_id=first.template_id,
                lot_count=len(lots),
                opened_count=sum(1 for l in lots if l.opened),
                total_quantity=total_qty.quantize(Decimal("0.01")),
                canonical_unit=canonical_unit,
                has_mixed_units=mixed,
                earliest_expiry=earliest_exp,
                days_remaining=min_days,
                worst_severity=_worst_severity([l.expiry_severity for l in lots]),
                allergen_state=merged_allergen_state,
                allergens=merged_allergens,
                precision_levels=precisions,
                lots=lots,
            )
        )

    sev_rank = {"OVERDUE": 0, "CRITICAL": 1, "UPCOMING": 2, "OK": 3, None: 4}
    ingredient_groups.sort(key=lambda g: (sev_rank.get(g.worst_severity, 4), g.display_name.lower()))

    # Build location groups (kitchen containers or containers currently holding food)
    food_lots_by_cid: dict[uuid.UUID, list[FoodLotOut]] = {}
    for lot in lot_outs:
        food_lots_by_cid.setdefault(lot.container_id, []).append(lot)

    location_groups: list[FoodLocationGroupOut] = []
    for cid, container in container_map.items():
        lots_here = food_lots_by_cid.get(cid, [])
        is_kitchen_named = container.name.strip().lower() in KITCHEN_CONTAINER_NAMES
        if not lots_here and not (is_kitchen_named and container.container_type != "LOCATION"):
            continue
        cpath, cname = _resolve_container_path(cid, container_map)
        att_cnt = sum(
            1
            for l in lots_here
            if l.expiry_severity in ("OVERDUE", "CRITICAL") or l.precision_level == "UNCONFIRMED"
        )
        location_groups.append(
            FoodLocationGroupOut(
                container_id=cid,
                container_name=cname or container.name,
                container_path=cpath or container.name,
                container_type=container.container_type,
                item_count=len(lots_here),
                attention_count=att_cnt,
                lots=lots_here,
            )
        )
    location_groups.sort(key=lambda lg: lg.container_path.lower())

    attention_items = [
        lot
        for lot in lot_outs
        if lot.expiry_severity in ("OVERDUE", "CRITICAL", "UPCOMING")
        or lot.opened
        or lot.precision_level == "UNCONFIRMED"
    ]

    # 30-day consumed & waste counters from append-only events
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    recent_events = session.execute(
        select(Event.event_type).where(
            Event.space_id == space_id,
            Event.event_type.in_(("FOOD_CONSUMED", "FOOD_WASTED")),
            Event.timestamp >= cutoff,
        )
    ).scalars().all()

    consumed_30d = sum(1 for et in recent_events if et == "FOOD_CONSUMED")
    waste_30d = sum(1 for et in recent_events if et == "FOOD_WASTED")

    summary = FoodOverviewSummaryOut(
        total_lots=len(lot_outs),
        ingredient_count=len(ingredient_groups),
        overdue_count=sum(1 for l in lot_outs if l.expiry_severity == "OVERDUE"),
        critical_count=sum(1 for l in lot_outs if l.expiry_severity == "CRITICAL"),
        upcoming_count=sum(1 for l in lot_outs if l.expiry_severity == "UPCOMING"),
        unconfirmed_count=sum(1 for l in lot_outs if l.precision_level == "UNCONFIRMED"),
        opened_count=sum(1 for l in lot_outs if l.opened),
        consumed_events_30d=consumed_30d,
        waste_events_30d=waste_30d,
    )

    return FoodOverviewOut(
        items=lot_outs,
        ingredient_groups=ingredient_groups,
        locations=location_groups,
        attention_items=attention_items,
        summary=summary,
    )


def consume_food(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: FoodConsumeRequest,
    trigger_restock: bool = True,
    task_instance_id: uuid.UUID | None = None,
    task_def_id: uuid.UUID | None = None,
) -> FoodConsumeResponseOut:
    from app.services.procurement_service import maybe_create_restock_suggestion

    template_map = _load_template_map(session, space_id)

    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"

    if payload.item_id is not None:
        item_stmt = select(Item).where(
            Item.id == payload.item_id,
            Item.space_id == space_id,
            Item.domain == "FOOD",
        )
        if is_pg:
            item_stmt = item_stmt.with_for_update()
        item = session.execute(item_stmt).scalar_one_or_none()
        if not item:
            raise FoodNotFoundError("Food item not found in this space")
        if item.status in INACTIVE_ALERT_STATUSES:
            raise FoodValidationError(f"Cannot consume item in inactive status '{item.status}'")
        target_lots = [item]
    else:
        norm_key = payload.ingredient_key
        if payload.template_id is not None:
            if payload.template_id not in template_map:
                raise FoodValidationError(f"Template '{payload.template_id}' not found in this space")
            if not norm_key:
                tpl = template_map[payload.template_id]
                tpl_meta = tpl.default_metadata if isinstance(tpl.default_metadata, dict) else {}
                raw_k = tpl_meta.get("ingredient_key")
                norm_key = raw_k.strip().lower() if isinstance(raw_k, str) and raw_k.strip() else tpl.name.strip().lower()

        active_stmt = (
            select(Item)
            .where(
                Item.space_id == space_id,
                Item.domain == "FOOD",
                Item.status.notin_(INACTIVE_ALERT_STATUSES),
            )
            .order_by(Item.id.asc())
        )
        if is_pg:
            active_stmt = active_stmt.with_for_update()
        active_items = list(session.execute(active_stmt).scalars().all())
        target_lots = []
        for it in active_items:
            if payload.template_id is not None and it.template_id == payload.template_id:
                target_lots.append(it)
            elif norm_key and (
                resolve_ingredient_key(it, template_map) == norm_key
                or it.name.strip().lower() == norm_key
            ):
                target_lots.append(it)

        if not target_lots:
            raise FoodValidationError("Ingen aktive beholdningslotter funnet for forbruk")

        target_lots.sort(key=fefo_sort_key)

    changes: list[FoodConsumeLotChangeOut] = []
    remaining_req = Decimal("0.00")

    if payload.consume_all:
        for lot in target_lots:
            old_qty = Decimal(str(lot.quantity if lot.quantity is not None else "0.00")).quantize(
                Decimal("0.01")
            )
            lot.quantity = Decimal("0.00")
            if lot.status in ("AVAILABLE", "IN_USE", "STORED", "RESERVED"):
                lot.status = "CONSUMED"
            changes.append(
                FoodConsumeLotChangeOut(
                    item_id=lot.id,
                    item_name=lot.name,
                    deducted_quantity=old_qty,
                    unit=lot.unit,
                    remaining_quantity=lot.quantity,
                    status=lot.status,
                )
            )
    else:
        req_qty = (
            Decimal(str(payload.quantity)).quantize(Decimal("0.01"))
            if payload.quantity is not None
            else Decimal("1.00")
        )
        req_unit = payload.unit or target_lots[0].unit or "pcs"
        remaining_req = req_qty

        # Prefer measurable lots before AVAILABLE_ONLY lots
        measurable = [l for l in target_lots if l.precision_level != "AVAILABLE_ONLY"]
        avail_only = [l for l in target_lots if l.precision_level == "AVAILABLE_ONLY"]
        ordered_lots = measurable + avail_only if measurable else target_lots

        had_compatible_unit = False
        for lot in ordered_lots:
            if remaining_req <= Decimal("0.00"):
                break
            lot_qty = Decimal(str(lot.quantity if lot.quantity is not None else "0.00")).quantize(
                Decimal("0.01")
            )
            if lot_qty <= Decimal("0.00"):
                continue

            if normalize_unit_key(req_unit) == normalize_unit_key(lot.unit):
                req_in_lot_unit = remaining_req
            else:
                req_in_lot_unit = convert_quantity(remaining_req, req_unit, lot.unit)

            if req_in_lot_unit is None:
                continue

            had_compatible_unit = True
            deduct_lot = min(lot_qty, req_in_lot_unit).quantize(Decimal("0.01"))
            if deduct_lot <= Decimal("0.00"):
                continue

            lot.quantity = max(Decimal("0.00"), (lot_qty - deduct_lot).quantize(Decimal("0.01")))
            if lot.quantity == Decimal("0.00") and lot.status in (
                "AVAILABLE",
                "IN_USE",
                "STORED",
                "RESERVED",
            ):
                lot.status = "CONSUMED"

            if deduct_lot >= req_in_lot_unit:
                remaining_req = Decimal("0.00")
            else:
                if normalize_unit_key(lot.unit) == normalize_unit_key(req_unit):
                    satisfied = deduct_lot
                else:
                    satisfied = convert_quantity(deduct_lot, lot.unit, req_unit) or Decimal("0.00")
                remaining_req = max(Decimal("0.00"), (remaining_req - satisfied).quantize(Decimal("0.01")))

            changes.append(
                FoodConsumeLotChangeOut(
                    item_id=lot.id,
                    item_name=lot.name,
                    deducted_quantity=deduct_lot,
                    unit=lot.unit,
                    remaining_quantity=lot.quantity,
                    status=lot.status,
                )
            )

        if not had_compatible_unit:
            raise FoodValidationError(
                f"Enhet '{req_unit}' kan ikke konverteres mot tilgjengelig beholderenhet"
            )

    if not changes:
        raise FoodValidationError("Ingen tilgjengelig mengde å trekke fra valgte lotter")

    session.flush()

    lots_by_id = {l.id: l for l in target_lots}
    for ch in changes:
        lot = lots_by_id[ch.item_id]
        updates_payload: dict[str, Any] = {"quantity": str(ch.remaining_quantity)}
        if ch.status == "CONSUMED":
            updates_payload["status"] = "CONSUMED"

        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="ITEM_UPDATED",
            payload={
                "item_id": str(lot.id),
                "updates": updates_payload,
                "reason": "task_consumable_deduction" if task_instance_id else "food_consumed",
                "task_instance_id": str(task_instance_id) if task_instance_id else None,
                "task_def_id": str(task_def_id) if task_def_id else None,
            },
        )

    first_lot = lots_by_id[changes[0].item_id]
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="FOOD_CONSUMED",
        payload={
            "item_id": str(first_lot.id),
            "name": first_lot.name,
            "template_id": str(payload.template_id) if payload.template_id else None,
            "ingredient_key": resolve_ingredient_key(first_lot, template_map),
            "lots": [c.model_dump(mode="json") for c in changes],
            "has_notes": bool(payload.notes and payload.notes.strip()),
            "task_instance_id": str(task_instance_id) if task_instance_id else None,
        },
    )

    restock_suggested = False
    if trigger_restock:
        for ch in changes:
            lot = lots_by_id[ch.item_id]
            suggestion = maybe_create_restock_suggestion(
                session=session,
                space_id=space_id,
                actor_id=actor_id,
                item=lot,
                source="TASK_RESTOCK" if task_instance_id else "LOW_STOCK",
                source_task_instance_id=task_instance_id,
            )
            if suggestion is not None:
                restock_suggested = True

    return FoodConsumeResponseOut(
        lots_updated=changes,
        remaining_requested=remaining_req,
        restock_suggested=restock_suggested,
    )


def register_food_waste(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: FoodWasteRequest,
) -> dict[str, Any]:
    from app.services.procurement_service import maybe_create_restock_suggestion

    bind = session.get_bind()
    item_stmt = select(Item).where(
        Item.id == item_id,
        Item.space_id == space_id,
        Item.domain == "FOOD",
    )
    if bind is not None and bind.dialect.name == "postgresql":
        item_stmt = item_stmt.with_for_update()
    item = session.execute(item_stmt).scalar_one_or_none()
    if not item:
        raise FoodNotFoundError("Food item not found in this space")
    if item.status in ("DISPOSED", "CONSUMED"):
        raise FoodValidationError(f"Cannot register waste on item with status '{item.status}'")

    old_qty = Decimal(str(item.quantity if item.quantity is not None else "0.00")).quantize(Decimal("0.01"))
    if payload.waste_all or payload.quantity is None or payload.quantity >= old_qty:
        wasted_qty = old_qty
        new_qty = Decimal("0.00")
    else:
        wasted_qty = Decimal(str(payload.quantity)).quantize(Decimal("0.01"))
        new_qty = (old_qty - wasted_qty).quantize(Decimal("0.01"))

    meta = dict(item.item_metadata or {})
    meta["last_waste_reason"] = payload.reason
    item.item_metadata = meta
    item.quantity = new_qty

    if new_qty == Decimal("0.00"):
        item.status = "DISPOSED"

    estimated_cost: Decimal | None = None
    raw_price = meta.get("last_purchase_price")
    if raw_price is not None and old_qty > Decimal("0.00"):
        try:
            price_dec = Decimal(str(raw_price))
            ratio = wasted_qty / old_qty
            estimated_cost = (price_dec * ratio).quantize(Decimal("0.01"))
        except Exception:
            estimated_cost = None

    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="FOOD_WASTED",
        payload={
            "item_id": str(item.id),
            "name": item.name,
            "wasted_quantity": str(wasted_qty),
            "remaining_quantity": str(new_qty),
            "unit": item.unit,
            "status": item.status,
            "reason": payload.reason,
            "has_notes": bool(payload.notes and payload.notes.strip()),
            "estimated_cost": str(estimated_cost) if estimated_cost is not None else None,
            "currency": meta.get("last_purchase_currency", "NOK"),
        },
    )

    suggestion = maybe_create_restock_suggestion(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        item=item,
        source="LOW_STOCK",
    )

    return {
        "item_id": str(item.id),
        "name": item.name,
        "wasted_quantity": str(wasted_qty),
        "remaining_quantity": str(new_qty),
        "unit": item.unit,
        "status": item.status,
        "reason": payload.reason,
        "restock_suggested": suggestion is not None,
    }


def mark_food_opened(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: FoodOpenRequest,
) -> dict[str, Any]:
    bind = session.get_bind()
    item_stmt = select(Item).where(
        Item.id == item_id,
        Item.space_id == space_id,
        Item.domain == "FOOD",
    )
    if bind is not None and bind.dialect.name == "postgresql":
        item_stmt = item_stmt.with_for_update()
    item = session.execute(item_stmt).scalar_one_or_none()
    if not item:
        raise FoodNotFoundError("Food item not found in this space")

    meta = dict(item.item_metadata or {})
    meta["opened"] = payload.opened
    if payload.opened:
        meta["opened_at"] = payload.opened_at or datetime.now(timezone.utc).date().isoformat()
    else:
        meta.pop("opened_at", None)
    if payload.expiry_date:
        meta["expiry_date"] = payload.expiry_date

    item.item_metadata = meta
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="FOOD_OPENED",
        payload={
            "item_id": str(item.id),
            "name": item.name,
            "opened": payload.opened,
            "opened_at": meta.get("opened_at"),
            "expiry_date": meta.get("expiry_date"),
        },
    )

    return {
        "item_id": str(item.id),
        "opened": payload.opened,
        "opened_at": meta.get("opened_at"),
        "expiry_date": meta.get("expiry_date"),
    }


def update_food_precision(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: FoodPrecisionUpdateRequest,
) -> dict[str, Any]:
    bind = session.get_bind()
    item_stmt = select(Item).where(
        Item.id == item_id,
        Item.space_id == space_id,
        Item.domain == "FOOD",
    )
    if bind is not None and bind.dialect.name == "postgresql":
        item_stmt = item_stmt.with_for_update()
    item = session.execute(item_stmt).scalar_one_or_none()
    if not item:
        raise FoodNotFoundError("Food item not found in this space")

    item.precision_level = payload.precision_level
    if payload.quantity is not None:
        item.quantity = Decimal(str(payload.quantity)).quantize(Decimal("0.01"))
    if payload.unit is not None:
        item.unit = payload.unit

    meta = dict(item.item_metadata or {})
    if payload.estimated_percent is not None:
        meta["estimated_percent"] = payload.estimated_percent
    elif payload.precision_level != "ESTIMATED":
        meta.pop("estimated_percent", None)

    if payload.precision_level in ("CONFIRMED", "AVAILABLE_ONLY"):
        meta["last_confirmed_at"] = datetime.now(timezone.utc).date().isoformat()

    item.item_metadata = meta
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="FOOD_PRECISION_UPDATED",
        payload={
            "item_id": str(item.id),
            "name": item.name,
            "precision_level": item.precision_level,
            "quantity": str(item.quantity),
            "unit": item.unit,
            "estimated_percent": meta.get("estimated_percent"),
        },
    )

    return {
        "item_id": str(item.id),
        "precision_level": item.precision_level,
        "quantity": str(item.quantity),
        "unit": item.unit,
        "estimated_percent": meta.get("estimated_percent"),
    }


def bootstrap_kitchen_locations(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    seed_food_templates: bool = True,
) -> dict[str, Any]:
    from app.services.template_service import seed_default_item_templates

    containers = list(
        session.execute(select(Container).where(Container.space_id == space_id)).scalars().all()
    )
    by_lower_name = {c.name.strip().lower(): c for c in containers}

    created_containers: list[dict[str, Any]] = []

    def _ensure_container(name: str, ctype: str, parent_id: uuid.UUID | None, desc: str) -> Container:
        existing = by_lower_name.get(name.lower())
        if existing is not None:
            return existing
        c = Container(
            id=uuid.uuid4(),
            space_id=space_id,
            parent_id=parent_id,
            name=name,
            container_type=ctype,
            description=desc,
        )
        session.add(c)
        session.flush()
        by_lower_name[name.lower()] = c
        created_containers.append({"id": str(c.id), "name": c.name, "container_type": c.container_type})
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="CONTAINER_CREATED",
            payload={
                "container_id": str(c.id),
                "name": c.name,
                "container_type": c.container_type,
                "parent_id": str(c.parent_id) if c.parent_id else None,
            },
        )
        return c

    kitchen = _ensure_container("Kjøkken", "LOCATION", None, "Kjøkken og matlagring")
    fridge = _ensure_container("Kjøleskap", "CONTAINER", kitchen.id, "Kjølevarer og meieri")
    freezer = _ensure_container("Fryser", "CONTAINER", kitchen.id, "Fryst kjøtt, fisk og grønnsaker")
    pantry = _ensure_container("Tørrvareskap", "CONTAINER", kitchen.id, "Tørrvarer, mel, ris og pasta")

    tpl_seeded = 0
    if seed_food_templates:
        seed_res = seed_default_item_templates(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            domain="FOOD",
        )
        tpl_seeded = seed_res.created_count

    return {
        "created_containers": created_containers,
        "kitchen_id": str(kitchen.id),
        "locations": [
            {"id": str(fridge.id), "name": fridge.name},
            {"id": str(freezer.id), "name": freezer.name},
            {"id": str(pantry.id), "name": pantry.name},
        ],
        "templates_seeded": tpl_seeded,
    }
