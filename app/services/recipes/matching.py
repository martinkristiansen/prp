from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.food import Recipe
from app.models.inventory import Item, ItemTemplate
from app.schemas.food import RecipeIngredientOut, RecipeOut
from app.services.food_service import resolve_allergen_state, resolve_ingredient_key
from app.services.lifecycle_service import INACTIVE_ALERT_STATUSES, parse_iso_date
from app.services.unit_service import convert_quantity, normalize_unit_key

VERIFIED_ALLERGEN_STATES = {"VERIFIED_CONTAINS", "VERIFIED_NONE"}
OPEN_TASK_INSTANCE_STATUSES = {"OPEN", "IN_PROGRESS", "SNOOZED", "SCHEDULED"}


class RecipeNotFoundError(LookupError):
    """Raised when a recipe or meal plan entry is not found in the active space (404)."""


class RecipeValidationError(ValueError):
    """Raised when a recipe or meal plan operation violates domain rules (400)."""


def _load_template_map(session: Session, space_id: uuid.UUID) -> dict[uuid.UUID, ItemTemplate]:
    rows = session.execute(
        select(ItemTemplate).where(ItemTemplate.space_id == space_id)
    ).scalars().all()
    return {t.id: t for t in rows}


def _find_template_by_key(
    template_map: dict[uuid.UUID, ItemTemplate],
    ingredient_key: str,
) -> ItemTemplate | None:
    norm = ingredient_key.strip().lower()
    for tpl in template_map.values():
        tpl_meta = tpl.default_metadata if isinstance(tpl.default_metadata, dict) else {}
        tpl_key = str(tpl_meta.get("ingredient_key") or "").strip().lower()
        if tpl_key == norm or tpl.name.strip().lower() == norm:
            return tpl
    return None


def _load_active_food_candidates(session: Session, space_id: uuid.UUID) -> list[Item]:
    return list(
        session.execute(
            select(Item).where(
                Item.space_id == space_id,
                Item.domain == "FOOD",
                Item.status.notin_(INACTIVE_ALERT_STATUSES),
            )
        )
        .scalars()
        .all()
    )


def _match_lots_for_ingredient(
    active_items: list[Item],
    template_map: dict[uuid.UUID, ItemTemplate],
    template_id: uuid.UUID | None,
    ingredient_key: str,
) -> list[Item]:
    norm_key = ingredient_key.strip().lower()
    matched: list[Item] = []
    for it in active_items:
        if template_id is not None and it.template_id == template_id:
            matched.append(it)
            continue
        if resolve_ingredient_key(it, template_map) == norm_key or it.name.strip().lower() == norm_key:
            matched.append(it)
    return matched


def _merge_lot_allergens(
    lots: list[Item],
    template: ItemTemplate | None,
) -> tuple[str, list[str]]:
    """
    Hard Allergen Safety Invariant:
    Returns ('UNKNOWN' | 'DECLARED_UNVERIFIED' | 'VERIFIED_NONE' | 'VERIFIED_CONTAINS', allergens).
    Only verified when active lots (or linked template if no active lots) are explicitly allergens_verified=True.
    """
    if lots:
        all_allergens: list[str] = []
        seen: set[str] = set()
        all_verified = True
        for lot in lots:
            st, algs = resolve_allergen_state(lot.item_metadata)
            if st not in VERIFIED_ALLERGEN_STATES:
                all_verified = False
            for a in algs:
                if a not in seen:
                    seen.add(a)
                    all_allergens.append(a)
        all_allergens.sort()
        if all_verified:
            return ("VERIFIED_CONTAINS" if all_allergens else "VERIFIED_NONE"), all_allergens
        return ("DECLARED_UNVERIFIED" if all_allergens else "UNKNOWN"), all_allergens

    if template is not None:
        st, algs = resolve_allergen_state(template.default_metadata)
        return st, sorted(algs)

    return "UNKNOWN", []


def evaluate_recipe(
    recipe: Recipe,
    active_items: list[Item],
    template_map: dict[uuid.UUID, ItemTemplate],
    servings: int | None = None,
    today: date | None = None,
) -> RecipeOut:
    today_date = today or date.today()
    soon_cutoff = today_date + timedelta(days=3)
    base_s = max(1, int(recipe.base_servings or 4))
    target_s = max(1, int(servings or base_s))
    scale_factor = Decimal(target_s) / Decimal(base_s)

    ing_outs: list[RecipeIngredientOut] = []
    expiring_lot_names: dict[uuid.UUID, str] = {}
    known_allergens_set: set[str] = set()
    all_ingredients_verified = len(recipe.ingredients) > 0

    missing_req = 0
    uncertain_req = 0
    available_req = 0
    required_count = 0
    coverage_sum = Decimal("0.00")

    sorted_ings = sorted(recipe.ingredients, key=lambda x: (x.sort_order, x.name.lower()))
    for ing in sorted_ings:
        scaled_qty = (Decimal(str(ing.quantity)) * scale_factor).quantize(Decimal("0.01"))
        if scaled_qty <= Decimal("0.00"):
            scaled_qty = Decimal("0.01")

        matched_lots = _match_lots_for_ingredient(
            active_items=active_items,
            template_map=template_map,
            template_id=ing.template_id,
            ingredient_key=ing.ingredient_key,
        )

        confirmed_qty = Decimal("0.00")
        has_uncertain_lot = False
        has_expiring_lot = False
        norm_target_unit = normalize_unit_key(ing.unit)

        for lot in matched_lots:
            lot_meta = lot.item_metadata if isinstance(lot.item_metadata, dict) else {}
            is_opened = bool(lot_meta.get("opened"))
            exp_date = parse_iso_date(lot_meta.get("expiry_date"))
            if is_opened or (exp_date is not None and exp_date <= soon_cutoff):
                has_expiring_lot = True
                expiring_lot_names[lot.id] = lot.name

            lot_qty = Decimal(str(lot.quantity if lot.quantity is not None else "0.00")).quantize(
                Decimal("0.01")
            )
            if lot.precision_level != "CONFIRMED":
                if lot.precision_level == "AVAILABLE_ONLY" or lot_qty > Decimal("0.00"):
                    has_uncertain_lot = True
                continue

            if lot_qty <= Decimal("0.00"):
                continue

            if normalize_unit_key(lot.unit) == norm_target_unit:
                converted = lot_qty
            else:
                converted = convert_quantity(lot_qty, lot.unit, ing.unit)

            if converted is None:
                has_uncertain_lot = True
            else:
                confirmed_qty = (confirmed_qty + converted).quantize(Decimal("0.01"))

        if confirmed_qty >= scaled_qty:
            stock_status = "AVAILABLE"
            missing_qty = Decimal("0.00")
            cov = Decimal("1.00")
        elif has_uncertain_lot:
            stock_status = "UNCERTAIN"
            missing_qty = max(Decimal("0.00"), (scaled_qty - confirmed_qty).quantize(Decimal("0.01")))
            cov = min(Decimal("0.75"), (confirmed_qty / scaled_qty) if scaled_qty > 0 else Decimal("0.50"))
        elif confirmed_qty > Decimal("0.00"):
            stock_status = "PARTIAL"
            missing_qty = (scaled_qty - confirmed_qty).quantize(Decimal("0.01"))
            cov = min(Decimal("0.99"), (confirmed_qty / scaled_qty))
        else:
            stock_status = "MISSING"
            missing_qty = scaled_qty
            cov = Decimal("0.00")

        tpl = template_map.get(ing.template_id) if ing.template_id else None
        allergen_state, allergens = _merge_lot_allergens(matched_lots, tpl)
        for alg in allergens:
            known_allergens_set.add(alg)
        if allergen_state not in VERIFIED_ALLERGEN_STATES:
            all_ingredients_verified = False

        if not ing.is_optional:
            required_count += 1
            coverage_sum += cov
            if stock_status == "AVAILABLE":
                available_req += 1
            elif stock_status == "UNCERTAIN":
                uncertain_req += 1
            else:
                missing_req += 1

        ing_outs.append(
            RecipeIngredientOut(
                id=ing.id,
                recipe_id=ing.recipe_id,
                name=ing.name,
                ingredient_key=ing.ingredient_key,
                template_id=ing.template_id,
                quantity=Decimal(str(ing.quantity)).quantize(Decimal("0.01")),
                unit=ing.unit,
                is_optional=ing.is_optional,
                substitute_note=ing.substitute_note,
                sort_order=ing.sort_order,
                scaled_quantity=scaled_qty,
                available_quantity=confirmed_qty,
                missing_quantity=missing_qty,
                stock_status=stock_status,
                has_expiring_lot=has_expiring_lot,
                allergen_state=allergen_state,
                allergens=allergens,
            )
        )

    coverage_ratio = (
        float((coverage_sum / Decimal(required_count)).quantize(Decimal("0.01")))
        if required_count > 0
        else 0.0
    )
    can_cook_now = required_count > 0 and missing_req == 0 and uncertain_req == 0
    allergen_verification_state = "VERIFIED" if all_ingredients_verified else "INCOMPLETE"

    return RecipeOut(
        id=recipe.id,
        space_id=recipe.space_id,
        title=recipe.title,
        summary=recipe.summary,
        category=recipe.category,
        base_servings=base_s,
        target_servings=target_s,
        prep_minutes=recipe.prep_minutes,
        steps=list(recipe.steps or []),
        tags=list(recipe.tags or []),
        equipment_notes=list(recipe.equipment_notes or []),
        experience_notes=list(recipe.experience_notes or []),
        knowledge_status=recipe.knowledge_status,
        linked_task_def_id=recipe.linked_task_def_id,
        linked_task_title=recipe.linked_task_def.title if recipe.linked_task_def else None,
        times_cooked=recipe.times_cooked,
        last_cooked_at=recipe.last_cooked_at,
        is_archived=recipe.is_archived,
        created_at=recipe.created_at,
        updated_at=recipe.updated_at,
        ingredients=ing_outs,
        can_cook_now=can_cook_now,
        missing_required_count=missing_req,
        uncertain_required_count=uncertain_req,
        available_required_count=available_req,
        coverage_ratio=coverage_ratio,
        expiring_lots_used_count=len(expiring_lot_names),
        expiring_lot_names=sorted(expiring_lot_names.values()),
        allergen_verification_state=allergen_verification_state,
        known_allergens=sorted(known_allergens_set),
    )
