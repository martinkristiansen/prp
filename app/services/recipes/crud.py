from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.food import Recipe, RecipeIngredient
from app.models.inventory import ItemTemplate
from app.models.tasks import TaskDefinition
from app.schemas.food import RecipeCreate, RecipeIngredientInput, RecipeOut, RecipeUpdate
from app.services.event_service import emit_event
from app.services.media_service import build_primary_media_maps
from app.services.recipes.matching import (
    RecipeNotFoundError,
    RecipeValidationError,
    _find_template_by_key,
    _load_active_food_candidates,
    _load_template_map,
    evaluate_recipe,
)
from app.services.template_service import seed_default_item_templates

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
            out.primary_media_origin = info.get("primary_media_origin")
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
        out.primary_media_origin = info.get("primary_media_origin")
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
    non_nullable_recipe_fields = ("title", "base_servings", "knowledge_status", "is_archived")
    for nf in non_nullable_recipe_fields:
        if nf in updates and updates[nf] is None:
            raise RecipeValidationError(f"Field '{nf}' cannot be null")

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

    from app.core.storage import get_storage_backend
    from app.models.media import MediaAttachment
    from app.services.media_service import schedule_post_commit_storage_delete

    media_rows = session.execute(
        select(MediaAttachment).where(
            MediaAttachment.space_id == space_id,
            MediaAttachment.recipe_id == recipe_id,
        )
    ).scalars().all()
    relpaths = [p for m in media_rows for p in (m.storage_relpath, m.thumb_relpath) if p]

    title = recipe.title
    session.delete(recipe)
    session.flush()
    if relpaths:
        schedule_post_commit_storage_delete(session, get_storage_backend(), relpaths)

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
