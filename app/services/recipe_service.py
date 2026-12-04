from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    ACTIVE_PROCUREMENT_STATUSES,
    Container,
    Item,
    ItemTemplate,
    MealPlanEntry,
    ProcurementItem,
    Recipe,
    RecipeIngredient,
    TaskDefinition,
    TaskInstance,
    TaskResourceRequirement,
)
from app.schemas import (
    FoodConsumeLotChangeOut,
    FoodConsumeRequest,
    ItemCreate,
    ItemOut,
    MealPlanEntryCreate,
    MealPlanEntryOut,
    MealPlanEntryUpdate,
    MealPlanShopMissingRequest,
    RecipeCookRequest,
    RecipeCookResponseOut,
    RecipeCreate,
    RecipeCreateTaskRequest,
    RecipeCreateTaskResponseOut,
    RecipeIngredientInput,
    RecipeIngredientOut,
    RecipeOut,
    RecipeShopMissingRequest,
    RecipeUpdate,
    ShopMissingResponseOut,
)
from app.services.event_service import emit_event
from app.services.media_service import build_primary_media_maps
from app.services.food_service import (
    KITCHEN_CONTAINER_NAMES,
    compute_aggregate_ingredient_stock,
    consume_food,
    resolve_allergen_state,
    resolve_ingredient_key,
)
from app.services.inventory_service import create_item
from app.services.lifecycle_service import INACTIVE_ALERT_STATUSES, parse_iso_date
from app.services.procurement_service import _enrich_procurement_items
from app.services.template_service import seed_default_item_templates
from app.services.unit_service import convert_quantity, normalize_unit_key

VERIFIED_ALLERGEN_STATES = {"VERIFIED_CONTAINS", "VERIFIED_NONE"}
OPEN_TASK_INSTANCE_STATUSES = {"OPEN", "IN_PROGRESS", "SNOOZED", "SCHEDULED"}


class RecipeNotFoundError(LookupError):
    """Raised when a recipe or meal plan entry is not found in the active space (404)."""


class RecipeValidationError(ValueError):
    """Raised when a recipe or meal plan operation violates domain rules (400)."""


NORWEGIAN_STARTER_RECIPES: list[dict[str, Any]] = [
    {
        "title": "Pannekaker",
        "summary": "Klassiske tynne hverdagspannekaker som fungerer til både middag og kveldsmat.",
        "category": "Hverdagsmiddag",
        "base_servings": 4,
        "prep_minutes": 25,
        "knowledge_status": "VERIFIED",
        "tags": ["rask", "barnevennlig", "meieri"],
        "steps": [
            "Visp egg og halvparten av melken sammen i en bolle.",
            "Sikt inn hvetemel og visp til en klumpfri røre, spe deretter med resten av melken.",
            "La røren svelle i 10–15 minutter før steking på middels varm panne.",
        ],
        "equipment_notes": ["Stekepanne", "Visp", "Litermål og bakebolle"],
        "ingredients": [
            {"name": "Melk", "ingredient_key": "melk", "quantity": Decimal("6.00"), "unit": "dl"},
            {"name": "Egg", "ingredient_key": "egg", "quantity": Decimal("4.00"), "unit": "stk"},
            {"name": "Hvetemel", "ingredient_key": "hvetemel", "quantity": Decimal("300.00"), "unit": "g"},
        ],
    },
    {
        "title": "Pasta Bolognese",
        "summary": "Enkel kjøttsaus med kjøttdeig, revne gulrøtter og kokt pasta.",
        "category": "Pasta",
        "base_servings": 4,
        "prep_minutes": 30,
        "knowledge_status": "VERIFIED",
        "tags": ["middag", "pasta", "kjøttdeig"],
        "steps": [
            "Brun kjøttdeig i varm gryte eller stekepanne.",
            "Tilsett finhakket eller revet gulrot og la det surre noen minutter før tomatsaus/vann kokes inn.",
            "Kok pasta etter anvisning på pakken og server med kjøttsausen.",
        ],
        "equipment_notes": ["Kjele til pasta", "Stekepanne / gryte"],
        "ingredients": [
            {"name": "Pasta", "ingredient_key": "pasta", "quantity": Decimal("400.00"), "unit": "g"},
            {"name": "Kjøttdeig", "ingredient_key": "kjøttdeig", "quantity": Decimal("400.00"), "unit": "g"},
            {"name": "Gulrøtter", "ingredient_key": "gulrøtter", "quantity": Decimal("200.00"), "unit": "g"},
            {"name": "Gulost", "ingredient_key": "gulost", "quantity": Decimal("100.00"), "unit": "g", "is_optional": True},
        ],
    },
    {
        "title": "Stekt ris med egg og grønnsaker",
        "summary": "Fin restemiddag som raskt bruker opp kokt eller tørr ris, gulrøtter og egg.",
        "category": "Rester & Wok",
        "base_servings": 3,
        "prep_minutes": 20,
        "knowledge_status": "VERIFIED",
        "tags": ["rester", "rask", "wok"],
        "steps": [
            "Kok ris (eller bruk ferdigkokt kald ris fra kjøleskapet).",
            "Stek terninger av gulrot raskt i varm panne og skyv til siden.",
            "Rør inn sammenvispede egg og vend inn risen til alt er gjennomvarmt.",
        ],
        "equipment_notes": ["Wok eller stor stekepanne"],
        "ingredients": [
            {"name": "Ris", "ingredient_key": "ris", "quantity": Decimal("300.00"), "unit": "g"},
            {"name": "Egg", "ingredient_key": "egg", "quantity": Decimal("3.00"), "unit": "stk"},
            {"name": "Gulrøtter", "ingredient_key": "gulrøtter", "quantity": Decimal("200.00"), "unit": "g"},
        ],
    },
    {
        "title": "Hjemmelaget pizza",
        "summary": "Fredagspizza med enkel gjærdeig eller bunn og smeltet gulost.",
        "category": "Helg",
        "base_servings": 4,
        "prep_minutes": 45,
        "knowledge_status": "DRAFT",
        "tags": ["pizza", "helg", "rester"],
        "steps": [
            "Bland hvetemel med lunkent vann (og evt. gjær/olje) og elt til smidig deig.",
            "Stek kjøttdeig med ønsket krydder og gjør klar pizzasaus.",
            "Kjevle ut bunnen, legg på fyll og revet gulost, og stek på høy varme til gyllen.",
        ],
        "equipment_notes": ["Stekebrett", "Bakepapir", "Ostehøvel / rivjern"],
        "ingredients": [
            {"name": "Hvetemel", "ingredient_key": "hvetemel", "quantity": Decimal("500.00"), "unit": "g"},
            {"name": "Gulost", "ingredient_key": "gulost", "quantity": Decimal("300.00"), "unit": "g"},
            {"name": "Kjøttdeig", "ingredient_key": "kjøttdeig", "quantity": Decimal("400.00"), "unit": "g", "is_optional": True},
        ],
    },
    {
        "title": "Omelett med ost",
        "summary": "Lynrask lunsj eller middag på 15 minutter uten hvetemel eller gluten.",
        "category": "Rask",
        "base_servings": 2,
        "prep_minutes": 15,
        "knowledge_status": "VERIFIED",
        "tags": ["rask", "lunsj", "egg"],
        "steps": [
            "Visp egg lett sammen med melk i en skål.",
            "Hell røren i middels varm stekepanne og trekk massen rolig inn mot midten.",
            "Dryss over revet eller skivet gulost når omeletten nesten har stivnet, og brett sammen.",
        ],
        "equipment_notes": ["Stekepanne med lokk"],
        "ingredients": [
            {"name": "Egg", "ingredient_key": "egg", "quantity": Decimal("4.00"), "unit": "stk"},
            {"name": "Melk", "ingredient_key": "melk", "quantity": Decimal("0.50"), "unit": "dl"},
            {"name": "Gulost", "ingredient_key": "gulost", "quantity": Decimal("100.00"), "unit": "g"},
        ],
    },
    {
        "title": "Makaronigrateng med ostesaus",
        "summary": "Kremet ovnsrett med pasta, hvit saus og gratinerte gulrøtter.",
        "category": "Ovnsrett",
        "base_servings": 4,
        "prep_minutes": 40,
        "knowledge_status": "DRAFT",
        "tags": ["ovnsrett", "pasta", "meieri"],
        "steps": [
            "Kok pasta nesten ferdig og skjær gulrøtter i små biter.",
            "Lag jevning av hvetemel og melk til en tykk hvit saus, og rør inn halvparten av osten.",
            "Bland alt i ildfast form, topp med resten av gulosten og stek i ovn på 200 °C i 20 min.",
        ],
        "equipment_notes": ["Ildfast form", "Kjele"],
        "ingredients": [
            {"name": "Pasta", "ingredient_key": "pasta", "quantity": Decimal("350.00"), "unit": "g"},
            {"name": "Melk", "ingredient_key": "melk", "quantity": Decimal("5.00"), "unit": "dl"},
            {"name": "Hvetemel", "ingredient_key": "hvetemel", "quantity": Decimal("50.00"), "unit": "g"},
            {"name": "Gulost", "ingredient_key": "gulost", "quantity": Decimal("200.00"), "unit": "g"},
            {"name": "Gulrøtter", "ingredient_key": "gulrøtter", "quantity": Decimal("150.00"), "unit": "g", "is_optional": True},
        ],
    },
    {
        "title": "Kjøttboller med gulrotstuing og ris",
        "summary": "Enkel husmannskost med stekte kjøttboller, kremet gulrot og kokt ris.",
        "category": "Husmannskost",
        "base_servings": 4,
        "prep_minutes": 35,
        "knowledge_status": "DRAFT",
        "tags": ["husmannskost", "middag"],
        "steps": [
            "Form kjøttdeig til små boller og stek gylne i panne.",
            "Kok ris etter anvisning.",
            "Kok terninger av gulrot møre, rør sammen en rask saus av melk og hvetemel og bland inn gulrøttene.",
        ],
        "equipment_notes": ["2 kjeler", "Stekepanne"],
        "ingredients": [
            {"name": "Kjøttdeig", "ingredient_key": "kjøttdeig", "quantity": Decimal("400.00"), "unit": "g"},
            {"name": "Ris", "ingredient_key": "ris", "quantity": Decimal("300.00"), "unit": "g"},
            {"name": "Gulrøtter", "ingredient_key": "gulrøtter", "quantity": Decimal("300.00"), "unit": "g"},
            {"name": "Melk", "ingredient_key": "melk", "quantity": Decimal("3.00"), "unit": "dl"},
            {"name": "Hvetemel", "ingredient_key": "hvetemel", "quantity": Decimal("30.00"), "unit": "g"},
        ],
    },
]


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


def _validate_recipe_links(
    session: Session,
    space_id: uuid.UUID,
    ingredients: list[RecipeIngredientInput] | None,
    linked_task_def_id: uuid.UUID | None,
) -> dict[uuid.UUID, ItemTemplate]:
    template_map = _load_template_map(session, space_id)

    if linked_task_def_id is not None:
        task_def = session.execute(
            select(TaskDefinition).where(
                TaskDefinition.id == linked_task_def_id,
                TaskDefinition.space_id == space_id,
            )
        ).scalar_one_or_none()
        if not task_def:
            raise RecipeValidationError("Linked TaskDefinition not found in this space")

    if ingredients:
        for ing in ingredients:
            if ing.template_id is not None and ing.template_id not in template_map:
                raise RecipeValidationError(
                    f"Template '{ing.template_id}' not found in this space"
                )
    return template_map


def _build_ingredient_rows(
    space_id: uuid.UUID,
    recipe_id: uuid.UUID,
    inputs: list[RecipeIngredientInput],
    template_map: dict[uuid.UUID, ItemTemplate],
) -> list[RecipeIngredient]:
    rows: list[RecipeIngredient] = []
    for idx, inp in enumerate(inputs):
        resolved_tpl = template_map.get(inp.template_id) if inp.template_id else None
        raw_key = inp.ingredient_key
        if not raw_key and resolved_tpl is not None:
            tpl_meta = resolved_tpl.default_metadata if isinstance(resolved_tpl.default_metadata, dict) else {}
            k = tpl_meta.get("ingredient_key")
            raw_key = str(k).strip().lower() if k else resolved_tpl.name.strip().lower()
        norm_key = (raw_key or inp.name).strip().lower()
        rows.append(
            RecipeIngredient(
                id=uuid.uuid4(),
                space_id=space_id,
                recipe_id=recipe_id,
                name=inp.name,
                ingredient_key=norm_key,
                template_id=inp.template_id,
                quantity=Decimal(str(inp.quantity)).quantize(Decimal("0.01")),
                unit=inp.unit,
                is_optional=inp.is_optional,
                substitute_note=inp.substitute_note,
                sort_order=inp.sort_order if inp.sort_order else idx,
            )
        )
    return rows


def list_recipes(
    session: Session,
    space_id: uuid.UUID,
    servings: int | None = None,
    search: str | None = None,
    category: str | None = None,
    max_prep_minutes: int | None = None,
    exclude_allergens: list[str] | None = None,
    allow_unverified_allergens: bool = False,
    include_archived: bool = False,
    sort: str = "suggested",
) -> list[RecipeOut]:
    stmt = (
        select(Recipe)
        .options(selectinload(Recipe.ingredients), selectinload(Recipe.linked_task_def))
        .where(Recipe.space_id == space_id)
    )
    if not include_archived:
        stmt = stmt.where(Recipe.is_archived.is_(False))

    rows = list(session.execute(stmt).scalars().all())
    active_items = _load_active_food_candidates(session, space_id)
    template_map = _load_template_map(session, space_id)

    search_norm = search.strip().lower() if search and search.strip() else None
    cat_norm = category.strip().lower() if category and category.strip() else None
    excluded_set = {a.strip().lower() for a in (exclude_allergens or []) if a.strip()}

    evaluated: list[RecipeOut] = []
    for r in rows:
        out = evaluate_recipe(
            recipe=r,
            active_items=active_items,
            template_map=template_map,
            servings=servings,
        )
        if search_norm:
            haystack = " ".join(
                [out.title, out.summary or "", out.category or "", *out.tags, *[i.name for i in out.ingredients]]
            ).lower()
            if search_norm not in haystack:
                continue
        if cat_norm and (out.category or "").strip().lower() != cat_norm:
            continue
        if max_prep_minutes is not None and out.prep_minutes > max_prep_minutes:
            continue
        if excluded_set:
            if any(alg in excluded_set for alg in out.known_allergens):
                continue
            # Hard Allergen Safety Invariant: never pass unverified recipes when allergen exclusion is requested
            if not allow_unverified_allergens and out.allergen_verification_state != "VERIFIED":
                continue
        evaluated.append(out)

    if sort == "title":
        evaluated.sort(key=lambda r: r.title.lower())
    else:
        evaluated.sort(
            key=lambda r: (
                0 if r.ingredients else 1,
                r.missing_required_count,
                r.uncertain_required_count,
                -r.expiring_lots_used_count,
                -r.coverage_ratio,
                r.prep_minutes,
                r.title.lower(),
            )
        )
    recipe_media = build_primary_media_maps(
        session, space_id, recipe_ids=[r.id for r in evaluated]
    )["recipes"]
    for out in evaluated:
        info = recipe_media.get(out.id)
        if info:
            out.primary_media_id = info["primary_media_id"]
            out.thumbnail_url = info["thumbnail_url"]
            out.image_url = info["image_url"]
    return evaluated


def get_recipe(
    session: Session,
    space_id: uuid.UUID,
    recipe_id: uuid.UUID,
    servings: int | None = None,
) -> RecipeOut:
    recipe = session.execute(
        select(Recipe)
        .options(selectinload(Recipe.ingredients), selectinload(Recipe.linked_task_def))
        .where(Recipe.id == recipe_id, Recipe.space_id == space_id)
    ).scalar_one_or_none()
    if not recipe:
        raise RecipeNotFoundError("Recipe not found in this space")
    active_items = _load_active_food_candidates(session, space_id)
    template_map = _load_template_map(session, space_id)
    out = evaluate_recipe(recipe, active_items, template_map, servings=servings)
    info = build_primary_media_maps(session, space_id, recipe_ids=[recipe.id])["recipes"].get(recipe.id)
    if info:
        out.primary_media_id = info["primary_media_id"]
        out.thumbnail_url = info["thumbnail_url"]
        out.image_url = info["image_url"]
    return out


def create_recipe(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: RecipeCreate,
) -> RecipeOut:
    template_map = _validate_recipe_links(
        session=session,
        space_id=space_id,
        ingredients=payload.ingredients,
        linked_task_def_id=payload.linked_task_def_id,
    )

    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=space_id,
        title=payload.title,
        summary=payload.summary.strip() if payload.summary and payload.summary.strip() else None,
        category=payload.category,
        base_servings=payload.base_servings,
        prep_minutes=payload.prep_minutes,
        steps=list(payload.steps),
        tags=list(payload.tags),
        equipment_notes=list(payload.equipment_notes),
        experience_notes=list(payload.experience_notes),
        knowledge_status=payload.knowledge_status,
        linked_task_def_id=payload.linked_task_def_id,
        created_by=actor_id,
    )
    session.add(recipe)
    session.flush()

    if payload.ingredients:
        ing_rows = _build_ingredient_rows(space_id, recipe.id, payload.ingredients, template_map)
        session.add_all(ing_rows)
        session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="RECIPE_CREATED",
        payload={
            "recipe_id": str(recipe.id),
            "title": recipe.title,
            "base_servings": recipe.base_servings,
            "prep_minutes": recipe.prep_minutes,
            "ingredient_count": len(payload.ingredients),
        },
    )
    session.expire(recipe, ["ingredients", "linked_task_def"])
    return get_recipe(session, space_id, recipe.id)


def update_recipe(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    recipe_id: uuid.UUID,
    payload: RecipeUpdate,
) -> RecipeOut:
    recipe = session.execute(
        select(Recipe)
        .options(selectinload(Recipe.ingredients), selectinload(Recipe.linked_task_def))
        .where(Recipe.id == recipe_id, Recipe.space_id == space_id)
    ).scalar_one_or_none()
    if not recipe:
        raise RecipeNotFoundError("Recipe not found in this space")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return get_recipe(session, space_id, recipe.id)

    template_map = _validate_recipe_links(
        session=session,
        space_id=space_id,
        ingredients=payload.ingredients,
        linked_task_def_id=payload.linked_task_def_id if "linked_task_def_id" in updates else None,
    )

    changed_fields: list[str] = []
    scalar_fields = (
        "title",
        "summary",
        "category",
        "base_servings",
        "prep_minutes",
        "steps",
        "tags",
        "equipment_notes",
        "experience_notes",
        "knowledge_status",
        "linked_task_def_id",
        "is_archived",
    )
    for field in scalar_fields:
        if field in updates:
            val = updates[field]
            if field == "summary":
                val = val.strip() if isinstance(val, str) and val.strip() else None
            elif field in ("steps", "tags", "equipment_notes", "experience_notes"):
                val = list(val or [])
            if getattr(recipe, field) != val:
                setattr(recipe, field, val)
                changed_fields.append(field)

    if payload.ingredients is not None:
        recipe.ingredients.clear()
        session.flush()
        if payload.ingredients:
            new_rows = _build_ingredient_rows(space_id, recipe.id, payload.ingredients, template_map)
            session.add_all(new_rows)
            session.flush()
        changed_fields.append("ingredients")

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="RECIPE_UPDATED",
        payload={
            "recipe_id": str(recipe.id),
            "title": recipe.title,
            "changed_fields": changed_fields,
        },
    )
    session.expire(recipe, ["ingredients", "linked_task_def"])
    return get_recipe(session, space_id, recipe.id)


def delete_recipe(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    recipe_id: uuid.UUID,
) -> None:
    recipe = session.execute(
        select(Recipe).where(Recipe.id == recipe_id, Recipe.space_id == space_id)
    ).scalar_one_or_none()
    if not recipe:
        raise RecipeNotFoundError("Recipe not found in this space")

    title = recipe.title
    session.delete(recipe)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="RECIPE_DELETED",
        payload={"recipe_id": str(recipe_id), "title": title},
    )


def seed_starter_recipes(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> dict[str, Any]:
    # Ensure Norwegian FOOD starter templates exist first so ingredients link to verified allergen templates
    seed_default_item_templates(session=session, space_id=space_id, actor_id=actor_id, domain="FOOD")
    template_map = _load_template_map(session, space_id)

    existing_titles = {
        t.strip().lower()
        for t in session.execute(select(Recipe.title).where(Recipe.space_id == space_id)).scalars().all()
    }

    created_titles: list[str] = []
    for entry in NORWEGIAN_STARTER_RECIPES:
        if entry["title"].strip().lower() in existing_titles:
            continue

        ing_inputs: list[RecipeIngredientInput] = []
        for idx, ing_spec in enumerate(entry["ingredients"]):
            tpl = _find_template_by_key(template_map, ing_spec["ingredient_key"])
            ing_inputs.append(
                RecipeIngredientInput(
                    name=ing_spec["name"],
                    ingredient_key=ing_spec["ingredient_key"],
                    template_id=tpl.id if tpl else None,
                    quantity=ing_spec["quantity"],
                    unit=ing_spec["unit"],
                    is_optional=bool(ing_spec.get("is_optional", False)),
                    sort_order=idx,
                )
            )

        rec_out = create_recipe(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            payload=RecipeCreate(
                title=entry["title"],
                summary=entry["summary"],
                category=entry["category"],
                base_servings=entry["base_servings"],
                prep_minutes=entry["prep_minutes"],
                knowledge_status=entry["knowledge_status"],
                tags=list(entry["tags"]),
                steps=list(entry["steps"]),
                equipment_notes=list(entry["equipment_notes"]),
                ingredients=ing_inputs,
            ),
        )
        created_titles.append(rec_out.title)
        existing_titles.add(rec_out.title.strip().lower())

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="RECIPES_SEEDED",
        payload={
            "created_count": len(created_titles),
            "created_titles": created_titles,
        },
    )
    return {
        "created_count": len(created_titles),
        "skipped_count": len(NORWEGIAN_STARTER_RECIPES) - len(created_titles),
        "created_titles": created_titles,
    }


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
                target_in_existing = convert_quantity(net_missing, req["unit"], existing_row.unit) or net_missing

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

    now_utc = datetime.now(timezone.utc)
    recipe.times_cooked = int(recipe.times_cooked or 0) + 1
    recipe.last_cooked_at = now_utc

    completed_entry_id: uuid.UUID | None = None
    if payload.meal_plan_entry_id is not None:
        entry = session.execute(
            select(MealPlanEntry).where(
                MealPlanEntry.id == payload.meal_plan_entry_id,
                MealPlanEntry.space_id == space_id,
            )
        ).scalar_one_or_none()
        if not entry:
            raise RecipeValidationError("MealPlanEntry not found in this space")
        entry.status = "COOKED"
        entry.cooked_at = now_utc
        completed_entry_id = entry.id

    pre_eval = evaluate_recipe(recipe, active_items, template_map, servings=target_servings)

    leftover_out: ItemOut | None = None
    if payload.create_leftover:
        lo_cid = payload.leftover_container_id or _pick_default_leftover_container(session, space_id)
        today_date = date.today()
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
