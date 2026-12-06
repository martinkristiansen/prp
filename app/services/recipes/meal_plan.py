from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.food import MealPlanEntry, Recipe
from app.models.inventory import Container
from app.models.procurement import ACTIVE_PROCUREMENT_STATUSES, ProcurementItem
from app.models.tasks import TaskDefinition, TaskInstance, TaskResourceRequirement
from app.schemas.food import (
    FoodConsumeLotChangeOut,
    FoodConsumeRequest,
    MealPlanEntryCreate,
    MealPlanEntryOut,
    MealPlanEntryUpdate,
    MealPlanShopMissingRequest,
    RecipeCookRequest,
    RecipeCookResponseOut,
    RecipeCreateTaskRequest,
    RecipeCreateTaskResponseOut,
    RecipeOut,
    RecipeShopMissingRequest,
    ShopMissingResponseOut,
)
from app.schemas.inventory import ItemCreate, ItemOut
from app.services.event_service import emit_event
from app.services.food_service import (
    KITCHEN_CONTAINER_NAMES,
    compute_aggregate_ingredient_stock,
    consume_food,
)
from app.services.inventory_service import create_item
from app.services.procurement_service import _enrich_procurement_items
from app.services.recipes.crud import get_recipe
from app.services.recipes.matching import (
    OPEN_TASK_INSTANCE_STATUSES,
    RecipeNotFoundError,
    RecipeValidationError,
    _find_template_by_key,
    _load_active_food_candidates,
    _load_template_map,
    _match_lots_for_ingredient,
    evaluate_recipe,
)
from app.services.unit_service import convert_quantity, normalize_unit_key


def _aggregate_missing_to_procurement(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    recipes_with_servings: list[tuple[Recipe, int]],
    include_uncertain: bool = False,
    include_optional: bool = False,
) -> ShopMissingResponseOut:
    template_map = _load_template_map(session, space_id)
    active_items = _load_active_food_candidates(session, space_id)

    # Aggregate gross demand per canonical key (prefer template_id when linked)
    demands: dict[str, dict[str, Any]] = {}
    for recipe, target_servings in recipes_with_servings:
        base_s = max(1, int(recipe.base_servings or 4))
        scale_factor = Decimal(max(1, target_servings)) / Decimal(base_s)
        for ing in recipe.ingredients:
            if ing.is_optional and not include_optional:
                continue
            scaled_qty = (Decimal(str(ing.quantity)) * scale_factor).quantize(Decimal("0.01"))
            if scaled_qty <= Decimal("0.00"):
                continue

            tpl = template_map.get(ing.template_id) if ing.template_id else _find_template_by_key(template_map, ing.ingredient_key)
            group_id = f"tpl:{tpl.id}" if tpl is not None else f"key:{ing.ingredient_key.strip().lower()}"

            if group_id not in demands:
                demands[group_id] = {
                    "template_id": tpl.id if tpl else ing.template_id,
                    "ingredient_key": ing.ingredient_key.strip().lower(),
                    "display_name": tpl.name if tpl else ing.name,
                    "category": tpl.category if tpl and tpl.category else "Matvarer",
                    "preferred_container_id": tpl.preferred_container_id if tpl else None,
                    "unit": ing.unit,
                    "total_qty": scaled_qty,
                }
            else:
                entry = demands[group_id]
                if normalize_unit_key(ing.unit) == normalize_unit_key(entry["unit"]):
                    entry["total_qty"] = (entry["total_qty"] + scaled_qty).quantize(Decimal("0.01"))
                else:
                    converted = convert_quantity(scaled_qty, ing.unit, entry["unit"])
                    if converted is not None:
                        entry["total_qty"] = (entry["total_qty"] + converted).quantize(Decimal("0.01"))
                    else:
                        # Separate incompatible unit line
                        alt_key = f"{group_id}:{normalize_unit_key(ing.unit)}"
                        if alt_key not in demands:
                            demands[alt_key] = {
                                "template_id": entry["template_id"],
                                "ingredient_key": entry["ingredient_key"],
                                "display_name": entry["display_name"],
                                "category": entry["category"],
                                "preferred_container_id": entry["preferred_container_id"],
                                "unit": ing.unit,
                                "total_qty": scaled_qty,
                            }
                        else:
                            demands[alt_key]["total_qty"] = (
                                demands[alt_key]["total_qty"] + scaled_qty
                            ).quantize(Decimal("0.01"))

    active_proc_rows = list(
        session.execute(
            select(ProcurementItem).where(
                ProcurementItem.space_id == space_id,
                ProcurementItem.status.in_(ACTIVE_PROCUREMENT_STATUSES),
            )
        )
        .scalars()
        .all()
    )

    created_count = 0
    updated_count = 0
    skipped_count = 0
    touched_rows: list[ProcurementItem] = []

    for req in demands.values():
        matched_lots = _match_lots_for_ingredient(
            active_items=active_items,
            template_map=template_map,
            template_id=req["template_id"],
            ingredient_key=req["ingredient_key"],
        )
        confirmed_qty = Decimal("0.00")
        has_uncertain = False
        for lot in matched_lots:
            lot_qty = Decimal(str(lot.quantity if lot.quantity is not None else "0.00")).quantize(
                Decimal("0.01")
            )
            if lot.precision_level != "CONFIRMED":
                has_uncertain = True
                continue
            if lot_qty <= Decimal("0.00"):
                continue
            if normalize_unit_key(lot.unit) == normalize_unit_key(req["unit"]):
                confirmed_qty = (confirmed_qty + lot_qty).quantize(Decimal("0.01"))
            else:
                conv = convert_quantity(lot_qty, lot.unit, req["unit"])
                if conv is not None:
                    confirmed_qty = (confirmed_qty + conv).quantize(Decimal("0.01"))
                else:
                    has_uncertain = True

        net_missing = (req["total_qty"] - confirmed_qty).quantize(Decimal("0.01"))
        if net_missing <= Decimal("0.00"):
            continue
        if has_uncertain and not include_uncertain:
            # Respect P1/uncertain stock (e.g. AVAILABLE_ONLY 'Har på lager') unless include_uncertain=True
            skipped_count += 1
            continue

        # Match existing active procurement row idempotently
        existing_row: ProcurementItem | None = None
        for p in active_proc_rows:
            if req["template_id"] is not None and p.template_id == req["template_id"]:
                if (
                    normalize_unit_key(p.unit) == normalize_unit_key(req["unit"])
                    or convert_quantity(net_missing, req["unit"], p.unit) is not None
                ):
                    existing_row = p
                    break
            elif p.title.strip().lower() == req["display_name"].strip().lower():
                if (
                    normalize_unit_key(p.unit) == normalize_unit_key(req["unit"])
                    or convert_quantity(net_missing, req["unit"], p.unit) is not None
                ):
                    existing_row = p
                    break

        if existing_row is not None:
            if normalize_unit_key(existing_row.unit) == normalize_unit_key(req["unit"]):
                target_in_existing = net_missing
            else:
                converted = convert_quantity(net_missing, req["unit"], existing_row.unit)
                if converted is None:
                    target_in_existing = net_missing
                elif converted == Decimal("0.00") and net_missing > Decimal("0.00"):
                    target_in_existing = Decimal("0.01")
                else:
                    target_in_existing = converted

            curr_qty = Decimal(str(existing_row.quantity)).quantize(Decimal("0.01"))
            changed = False
            if target_in_existing > curr_qty:
                existing_row.quantity = target_in_existing
                changed = True
            if existing_row.status == "SUGGESTED":
                existing_row.status = "PLANNED"
                changed = True
            if existing_row.source in ("TASK_RESTOCK", "LOW_STOCK", "SUGGESTED"):
                existing_row.source = "MEAL_PLAN"
                changed = True

            if changed:
                session.flush()
                emit_event(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    event_type="PROCUREMENT_ITEM_UPDATED",
                    payload={
                        "procurement_item_id": str(existing_row.id),
                        "title": existing_row.title,
                        "status": existing_row.status,
                        "quantity": str(existing_row.quantity),
                        "unit": existing_row.unit,
                        "source": existing_row.source,
                    },
                )
                updated_count += 1
            else:
                skipped_count += 1
            touched_rows.append(existing_row)
            continue

        # Determine preferred container (template preferred or first matching kitchen container)
        preferred_cid = req["preferred_container_id"]
        if preferred_cid is None and matched_lots:
            preferred_cid = matched_lots[0].container_id

        new_proc = ProcurementItem(
            id=uuid.uuid4(),
            space_id=space_id,
            title=req["display_name"],
            status="PLANNED",
            source="MEAL_PLAN",
            domain="FOOD",
            quantity=net_missing,
            unit=req["unit"],
            category=req["category"],
            template_id=req["template_id"],
            preferred_container_id=preferred_cid,
            currency="NOK",
            created_by=actor_id,
        )
        session.add(new_proc)
        session.flush()
        active_proc_rows.append(new_proc)
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="PROCUREMENT_ITEM_CREATED",
            payload={
                "procurement_item_id": str(new_proc.id),
                "title": new_proc.title,
                "status": new_proc.status,
                "source": new_proc.source,
                "domain": new_proc.domain,
                "quantity": str(new_proc.quantity),
                "unit": new_proc.unit,
            },
        )
        created_count += 1
        touched_rows.append(new_proc)

    return ShopMissingResponseOut(
        created_count=created_count,
        updated_count=updated_count,
        skipped_count=skipped_count,
        items=_enrich_procurement_items(session, space_id, touched_rows),
    )


def shop_missing_for_recipe(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    recipe_id: uuid.UUID,
    payload: RecipeShopMissingRequest,
) -> ShopMissingResponseOut:
    recipe = session.execute(
        select(Recipe)
        .options(selectinload(Recipe.ingredients))
        .where(Recipe.id == recipe_id, Recipe.space_id == space_id)
    ).scalar_one_or_none()
    if not recipe:
        raise RecipeNotFoundError("Recipe not found in this space")

    target_servings = payload.servings or recipe.base_servings
    return _aggregate_missing_to_procurement(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        recipes_with_servings=[(recipe, target_servings)],
        include_uncertain=payload.include_uncertain,
        include_optional=payload.include_optional,
    )


def shop_missing_for_meal_plan(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: MealPlanShopMissingRequest,
) -> ShopMissingResponseOut:
    stmt = (
        select(MealPlanEntry)
        .options(selectinload(MealPlanEntry.recipe).selectinload(Recipe.ingredients))
        .where(
            MealPlanEntry.space_id == space_id,
            MealPlanEntry.status == "PLANNED",
            MealPlanEntry.recipe_id.is_not(None),
        )
    )
    if payload.date_from:
        stmt = stmt.where(MealPlanEntry.planned_date >= payload.date_from)
    if payload.date_to:
        stmt = stmt.where(MealPlanEntry.planned_date <= payload.date_to)

    entries = list(session.execute(stmt).scalars().all())
    pairs = [(e.recipe, e.servings) for e in entries if e.recipe is not None]
    return _aggregate_missing_to_procurement(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        recipes_with_servings=pairs,
        include_uncertain=payload.include_uncertain,
        include_optional=False,
    )


def _pick_default_leftover_container(session: Session, space_id: uuid.UUID) -> uuid.UUID:
    containers = list(
        session.execute(select(Container).where(Container.space_id == space_id)).scalars().all()
    )
    if not containers:
        raise RecipeValidationError("Space has no containers for leftover storage")
    for preferred in ("kjøleskap", "fridge", "fryser", "freezer"):
        for c in containers:
            if c.name.strip().lower() == preferred:
                return c.id
    for c in containers:
        if c.name.strip().lower() in KITCHEN_CONTAINER_NAMES:
            return c.id
    return containers[0].id


def cook_recipe(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    recipe_id: uuid.UUID,
    payload: RecipeCookRequest,
) -> RecipeCookResponseOut:
    recipe = session.execute(
        select(Recipe)
        .options(selectinload(Recipe.ingredients), selectinload(Recipe.linked_task_def))
        .where(Recipe.id == recipe_id, Recipe.space_id == space_id)
    ).scalar_one_or_none()
    if not recipe:
        raise RecipeNotFoundError("Recipe not found in this space")

    now_utc = datetime.now(timezone.utc)
    completed_entry_id: uuid.UUID | None = None
    if payload.meal_plan_entry_id is not None:
        # BUG-007: Atomic conditional claim prevents double-cooking a MealPlanEntry
        from sqlalchemy import update

        claim_res = session.execute(
            update(MealPlanEntry)
            .where(
                MealPlanEntry.id == payload.meal_plan_entry_id,
                MealPlanEntry.space_id == space_id,
                MealPlanEntry.status != "COOKED",
            )
            .values(status="COOKED", cooked_at=now_utc)
        )
        if claim_res.rowcount != 1:
            raise RecipeValidationError("MealPlanEntry not found in this space or already cooked")
        completed_entry_id = payload.meal_plan_entry_id

    target_servings = payload.servings or recipe.base_servings
    base_s = max(1, int(recipe.base_servings or 4))
    scale_factor = Decimal(target_servings) / Decimal(base_s)

    override_by_id = {ov.ingredient_id: ov for ov in payload.overrides if ov.ingredient_id is not None}
    override_by_key = {ov.ingredient_key: ov for ov in payload.overrides if ov.ingredient_key}

    active_items = _load_active_food_candidates(session, space_id)
    template_map = _load_template_map(session, space_id)
    lot_changes: list[FoodConsumeLotChangeOut] = []

    for ing in sorted(recipe.ingredients, key=lambda x: (x.sort_order, x.name.lower())):
        ov = override_by_id.get(ing.id) or override_by_key.get(ing.ingredient_key)
        if ov is not None:
            if ov.skip or ov.quantity <= Decimal("0.00"):
                continue
            deduct_qty = Decimal(str(ov.quantity)).quantize(Decimal("0.01"))
            deduct_unit = ov.unit or ing.unit
        else:
            if ing.is_optional:
                continue
            deduct_qty = (Decimal(str(ing.quantity)) * scale_factor).quantize(Decimal("0.01"))
            deduct_unit = ing.unit

        if deduct_qty <= Decimal("0.00"):
            continue

        matched_lots = _match_lots_for_ingredient(
            active_items=active_items,
            template_map=template_map,
            template_id=ing.template_id,
            ingredient_key=ing.ingredient_key,
        )
        # Filter down to lots that currently have convertible positive quantity
        convertible_stock, _mixed, _lots = compute_aggregate_ingredient_stock(
            session=session,
            space_id=space_id,
            target_unit=deduct_unit,
            template_id=ing.template_id,
            ingredient_key=ing.ingredient_key,
        )
        if not matched_lots or convertible_stock <= Decimal("0.00"):
            continue

        actual_to_deduct = min(deduct_qty, convertible_stock).quantize(Decimal("0.01"))
        if actual_to_deduct <= Decimal("0.00"):
            continue

        consume_res = consume_food(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            payload=FoodConsumeRequest(
                template_id=ing.template_id,
                ingredient_key=ing.ingredient_key,
                quantity=actual_to_deduct,
                unit=deduct_unit,
                notes=f"Laget oppskrift: {recipe.title}",
            ),
            trigger_restock=True,
        )
        lot_changes.extend(consume_res.lots_updated)
        # Refresh active items list in case a lot became CONSUMED before subsequent lines
        active_items = _load_active_food_candidates(session, space_id)

    if payload.new_experience_note:
        existing_notes = list(recipe.experience_notes or [])
        if payload.new_experience_note not in existing_notes:
            recipe.experience_notes = [*existing_notes, payload.new_experience_note]

    if payload.mark_verified:
        recipe.knowledge_status = "VERIFIED"

    from sqlalchemy import func, update

    session.flush()
    session.execute(
        update(Recipe)
        .where(Recipe.id == recipe.id, Recipe.space_id == space_id)
        .values(
            times_cooked=func.coalesce(Recipe.times_cooked, 0) + 1,
            last_cooked_at=now_utc,
        )
    )
    session.refresh(recipe)

    pre_eval = evaluate_recipe(recipe, active_items, template_map, servings=target_servings)

    leftover_out: ItemOut | None = None
    if payload.create_leftover:
        lo_cid = payload.leftover_container_id or _pick_default_leftover_container(session, space_id)
        today_date = datetime.now(timezone.utc).date()
        lo_exp = (today_date + timedelta(days=payload.leftover_expiry_days)).isoformat()
        lo_item = create_item(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            container_id=lo_cid,
            payload=ItemCreate(
                name=payload.leftover_name or f"Rester: {recipe.title}",
                domain="FOOD",
                quantity=payload.leftover_quantity,
                unit=payload.leftover_unit,
                precision_level="CONFIRMED",
                tags=["rester", "middag"],
                item_metadata={
                    "food_category": "Rester",
                    "perishable": True,
                    "opened": True,
                    "opened_at": today_date.isoformat(),
                    "expiry_date": lo_exp,
                    "allergens": list(pre_eval.known_allergens),
                    "allergens_verified": pre_eval.allergen_verification_state == "VERIFIED",
                    "icon": "food",
                },
            ),
            extra_event_payload={"source_recipe_id": str(recipe.id)},
        )
        leftover_out = ItemOut.model_validate(lo_item)

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="RECIPE_COOKED",
        payload={
            "recipe_id": str(recipe.id),
            "title": recipe.title,
            "servings": target_servings,
            "lots_affected": len(lot_changes),
            "leftover_item_id": str(leftover_out.id) if leftover_out else None,
            "meal_plan_entry_id": str(completed_entry_id) if completed_entry_id else None,
        },
    )

    session.expire(recipe, ["ingredients", "linked_task_def"])
    refreshed_recipe = get_recipe(session, space_id, recipe.id, servings=target_servings)
    return RecipeCookResponseOut(
        recipe=refreshed_recipe,
        lot_changes=lot_changes,
        leftover_item=leftover_out,
        meal_plan_entry_id=completed_entry_id,
    )


def create_task_from_recipe(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    recipe_id: uuid.UUID,
    payload: RecipeCreateTaskRequest,
) -> RecipeCreateTaskResponseOut:
    recipe = session.execute(
        select(Recipe)
        .options(selectinload(Recipe.ingredients))
        .where(Recipe.id == recipe_id, Recipe.space_id == space_id)
    ).scalar_one_or_none()
    if not recipe:
        raise RecipeNotFoundError("Recipe not found in this space")

    target_servings = payload.servings or recipe.base_servings
    base_s = max(1, int(recipe.base_servings or 4))
    scale_factor = Decimal(target_servings) / Decimal(base_s)

    created_def = False
    task_def: TaskDefinition | None = None
    if recipe.linked_task_def_id is not None:
        task_def = session.execute(
            select(TaskDefinition).where(
                TaskDefinition.id == recipe.linked_task_def_id,
                TaskDefinition.space_id == space_id,
                TaskDefinition.is_archived.is_(False),
            )
        ).scalar_one_or_none()

    if task_def is None:
        task_def = TaskDefinition(
            id=uuid.uuid4(),
            space_id=space_id,
            title=f"Lag mat: {recipe.title}",
            summary=recipe.summary,
            category=recipe.category or "Matlaging",
            estimated_minutes=max(1, recipe.prep_minutes),
            difficulty_weight=2,
            base_points=15,
            knowledge_status=recipe.knowledge_status,
            knowledge_content={
                "steps": list(recipe.steps or []),
                "pitfalls": list(recipe.experience_notes or []),
                "equipment_notes": list(recipe.equipment_notes or []),
            },
            default_assignment_mode="BOUNTY_POOL",
        )
        session.add(task_def)
        session.flush()

        for ing in recipe.ingredients:
            if ing.is_optional:
                continue
            scaled_qty = (Decimal(str(ing.quantity)) * scale_factor).quantize(Decimal("0.01"))
            session.add(
                TaskResourceRequirement(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    task_def_id=task_def.id,
                    resource_id=None,
                    template_id=ing.template_id,
                    ingredient_key=ing.ingredient_key,
                    unit=ing.unit,
                    quantity_needed=scaled_qty,
                    is_consumable=True,
                )
            )
        session.flush()

        recipe.linked_task_def_id = task_def.id
        created_def = True
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="TASK_DEFINITION_CREATED",
            payload={
                "task_def_id": str(task_def.id),
                "title": task_def.title,
                "source_recipe_id": str(recipe.id),
            },
        )

    open_instance = session.execute(
        select(TaskInstance).where(
            TaskInstance.space_id == space_id,
            TaskInstance.task_def_id == task_def.id,
            TaskInstance.status.in_(OPEN_TASK_INSTANCE_STATUSES),
        )
    ).scalars().first()

    created_instance = False
    if open_instance is None:
        now_utc = datetime.now(timezone.utc)
        open_instance = TaskInstance(
            id=uuid.uuid4(),
            space_id=space_id,
            task_def_id=task_def.id,
            status="OPEN",
            available_at=now_utc,
            due_at=payload.due_at,
        )
        session.add(open_instance)
        session.flush()
        created_instance = True
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="TASK_INSTANCE_CREATED",
            payload={
                "task_instance_id": str(open_instance.id),
                "task_def_id": str(task_def.id),
                "source_recipe_id": str(recipe.id),
            },
        )

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="RECIPE_TASK_LINKED",
        payload={
            "recipe_id": str(recipe.id),
            "task_def_id": str(task_def.id),
            "task_instance_id": str(open_instance.id),
            "created_definition": created_def,
            "created_instance": created_instance,
        },
    )

    return RecipeCreateTaskResponseOut(
        created_definition=created_def,
        created_instance=created_instance,
        task_definition_id=task_def.id,
        task_instance_id=open_instance.id,
        task_title=task_def.title,
    )


def _enrich_meal_plan_entries(
    session: Session,
    space_id: uuid.UUID,
    entries: list[MealPlanEntry],
) -> list[MealPlanEntryOut]:
    if not entries:
        return []
    active_items = _load_active_food_candidates(session, space_id)
    template_map = _load_template_map(session, space_id)
    out: list[MealPlanEntryOut] = []
    for entry in entries:
        rec_eval: RecipeOut | None = None
        if entry.recipe is not None:
            rec_eval = evaluate_recipe(
                recipe=entry.recipe,
                active_items=active_items,
                template_map=template_map,
                servings=entry.servings,
            )
        item_out = MealPlanEntryOut.model_validate(entry)
        item_out.recipe_title = rec_eval.title if rec_eval else entry.custom_title
        item_out.prep_minutes = rec_eval.prep_minutes if rec_eval else None
        item_out.can_cook_now = rec_eval.can_cook_now if rec_eval else False
        item_out.missing_required_count = rec_eval.missing_required_count if rec_eval else 0
        out.append(item_out)
    return out


def list_meal_plan_entries(
    session: Session,
    space_id: uuid.UUID,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[MealPlanEntryOut]:
    stmt = (
        select(MealPlanEntry)
        .options(selectinload(MealPlanEntry.recipe).selectinload(Recipe.ingredients))
        .where(MealPlanEntry.space_id == space_id)
    )
    if date_from:
        stmt = stmt.where(MealPlanEntry.planned_date >= date_from)
    if date_to:
        stmt = stmt.where(MealPlanEntry.planned_date <= date_to)
    stmt = stmt.order_by(MealPlanEntry.planned_date.asc(), MealPlanEntry.created_at.asc())
    rows = list(session.execute(stmt).scalars().all())
    return _enrich_meal_plan_entries(session, space_id, rows)


def create_meal_plan_entry(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: MealPlanEntryCreate,
) -> MealPlanEntryOut:
    if payload.recipe_id is not None:
        recipe = session.execute(
            select(Recipe).where(Recipe.id == payload.recipe_id, Recipe.space_id == space_id)
        ).scalar_one_or_none()
        if not recipe:
            raise RecipeValidationError("Recipe not found in this space")

    entry = MealPlanEntry(
        id=uuid.uuid4(),
        space_id=space_id,
        planned_date=payload.planned_date,
        meal_slot=payload.meal_slot,
        recipe_id=payload.recipe_id,
        custom_title=payload.custom_title,
        servings=payload.servings,
        status="PLANNED",
        notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
        created_by=actor_id,
    )
    session.add(entry)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEAL_PLAN_ENTRY_CREATED",
        payload={
            "meal_plan_entry_id": str(entry.id),
            "planned_date": entry.planned_date,
            "meal_slot": entry.meal_slot,
            "recipe_id": str(entry.recipe_id) if entry.recipe_id else None,
            "custom_title": entry.custom_title,
            "servings": entry.servings,
        },
    )
    loaded = session.execute(
        select(MealPlanEntry)
        .options(selectinload(MealPlanEntry.recipe).selectinload(Recipe.ingredients))
        .where(MealPlanEntry.id == entry.id, MealPlanEntry.space_id == space_id)
    ).scalar_one()
    return _enrich_meal_plan_entries(session, space_id, [loaded])[0]


def update_meal_plan_entry(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    entry_id: uuid.UUID,
    payload: MealPlanEntryUpdate,
) -> MealPlanEntryOut:
    entry = session.execute(
        select(MealPlanEntry)
        .options(selectinload(MealPlanEntry.recipe).selectinload(Recipe.ingredients))
        .where(MealPlanEntry.id == entry_id, MealPlanEntry.space_id == space_id)
    ).scalar_one_or_none()
    if not entry:
        raise RecipeNotFoundError("Meal plan entry not found in this space")

    updates = payload.model_dump(exclude_unset=True)
    if "recipe_id" in updates and payload.recipe_id is not None:
        recipe = session.execute(
            select(Recipe).where(Recipe.id == payload.recipe_id, Recipe.space_id == space_id)
        ).scalar_one_or_none()
        if not recipe:
            raise RecipeValidationError("Recipe not found in this space")

    for nf in ("planned_date", "meal_slot", "servings", "status"):
        if nf in updates and updates[nf] is None:
            raise RecipeValidationError(f"Field '{nf}' cannot be null")

    for field in ("planned_date", "meal_slot", "recipe_id", "custom_title", "servings", "status", "notes"):
        if field in updates:
            val = updates[field]
            if field == "notes":
                val = val.strip() if isinstance(val, str) and val.strip() else None
            setattr(entry, field, val)

    if updates.get("status") == "COOKED" and entry.cooked_at is None:
        entry.cooked_at = datetime.now(timezone.utc)

    if entry.recipe_id is None and not entry.custom_title:
        raise RecipeValidationError("Either recipe_id or custom_title is required")

    session.flush()
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEAL_PLAN_ENTRY_UPDATED",
        payload={
            "meal_plan_entry_id": str(entry.id),
            "planned_date": entry.planned_date,
            "status": entry.status,
            "servings": entry.servings,
        },
    )
    session.expire(entry, ["recipe"])
    reloaded = session.execute(
        select(MealPlanEntry)
        .options(selectinload(MealPlanEntry.recipe).selectinload(Recipe.ingredients))
        .where(MealPlanEntry.id == entry.id, MealPlanEntry.space_id == space_id)
    ).scalar_one()
    return _enrich_meal_plan_entries(session, space_id, [reloaded])[0]


def delete_meal_plan_entry(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    entry_id: uuid.UUID,
) -> None:
    entry = session.execute(
        select(MealPlanEntry).where(MealPlanEntry.id == entry_id, MealPlanEntry.space_id == space_id)
    ).scalar_one_or_none()
    if not entry:
        raise RecipeNotFoundError("Meal plan entry not found in this space")

    planned_date = entry.planned_date
    session.delete(entry)
    session.flush()
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEAL_PLAN_ENTRY_DELETED",
        payload={"meal_plan_entry_id": str(entry_id), "planned_date": planned_date},
    )
