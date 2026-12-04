from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.inventory import Container, Item, ItemTemplate
from app.schemas.inventory import (
    ItemTemplateCreate,
    ItemTemplateOut,
    ItemTemplateSeedOut,
    ItemTemplateUpdate,
)
from app.services.event_service import emit_event
from app.services.procurement_service import _build_container_map, _resolve_container_path


class TemplateNotFoundError(LookupError):
    """Raised when an item template is not found in the active space (404)."""


class TemplateValidationError(ValueError):
    """Raised when item template validation fails (400)."""


class TemplateConflictError(ValueError):
    """Raised when an item template name collides within the active space (409)."""


DEFAULT_STARTER_TEMPLATES: list[dict[str, Any]] = [
    {
        "name": "IKEA SAMLA 45L boks",
        "domain": "ASSET",
        "category": "Oppbevaring",
        "default_quantity": Decimal("1.00"),
        "default_unit": "pcs",
        "default_tags": ["oppbevaring", "boks", "samla"],
        "default_metadata": {
            "brand": "IKEA",
            "model": "SAMLA 45L",
            "dimensions_mm": "560x390x280",
            "icon": "box",
        },
    },
    {
        "name": "IKEA SAMLA 22L boks",
        "domain": "ASSET",
        "category": "Oppbevaring",
        "default_quantity": Decimal("1.00"),
        "default_unit": "pcs",
        "default_tags": ["oppbevaring", "boks", "samla"],
        "default_metadata": {
            "brand": "IKEA",
            "model": "SAMLA 22L",
            "dimensions_mm": "390x280x280",
            "icon": "box",
        },
    },
    {
        "name": "Sikringer 16A",
        "domain": "CONSUMABLE",
        "category": "Elektro",
        "default_quantity": Decimal("4.00"),
        "default_unit": "pcs",
        "default_tags": ["elektro", "sikring", "forbruk"],
        "default_metadata": {"restock_threshold": 2, "icon": "cable"},
    },
    {
        "name": "AA-batteripakke",
        "domain": "CONSUMABLE",
        "category": "Batterier",
        "default_quantity": Decimal("8.00"),
        "default_unit": "pcs",
        "default_tags": ["batteri", "aa", "forbruk"],
        "default_metadata": {"restock_threshold": 4, "icon": "battery"},
    },
    {
        "name": "Color-vaskemiddel",
        "domain": "CONSUMABLE",
        "category": "Renhold",
        "default_quantity": Decimal("1.00"),
        "default_unit": "l",
        "default_tags": ["vaskemiddel", "klesvask", "forbruk"],
        "default_metadata": {"restock_threshold": 0.5, "icon": "package"},
    },
    {
        "name": "Standard bærbar PC",
        "domain": "ASSET",
        "category": "Data & IT",
        "default_quantity": Decimal("1.00"),
        "default_unit": "pcs",
        "default_tags": ["laptop", "pc", "elektronikk"],
        "default_metadata": {"icon": "laptop"},
    },
]

FOOD_STARTER_TEMPLATES: list[dict[str, Any]] = [
    # FOOD starter templates (EPIC 4)
    {
        "name": "Melk",
        "domain": "FOOD",
        "category": "Meieri",
        "default_quantity": Decimal("1.00"),
        "default_unit": "l",
        "default_tags": ["meieri", "mat", "kjøleskap"],
        "default_metadata": {
            "ingredient_key": "melk",
            "food_category": "Meieri",
            "perishable": True,
            "allergens": ["melk"],
            "allergens_verified": True,
            "restock_threshold": 0.5,
            "icon": "food",
        },
    },
    {
        "name": "Egg",
        "domain": "FOOD",
        "category": "Meieri & Egg",
        "default_quantity": Decimal("12.00"),
        "default_unit": "stk",
        "default_tags": ["egg", "mat", "kjøleskap"],
        "default_metadata": {
            "ingredient_key": "egg",
            "food_category": "Meieri & Egg",
            "perishable": True,
            "allergens": ["egg"],
            "allergens_verified": True,
            "restock_threshold": 4,
            "icon": "food",
        },
    },
    {
        "name": "Gulrøtter",
        "domain": "FOOD",
        "category": "Grønnsaker",
        "default_quantity": Decimal("500.00"),
        "default_unit": "g",
        "default_tags": ["grønnsaker", "mat"],
        "default_metadata": {
            "ingredient_key": "gulrøtter",
            "food_category": "Grønnsaker",
            "perishable": True,
            "allergens": [],
            "allergens_verified": True,
            "icon": "food",
        },
    },
    {
        "name": "Gulost",
        "domain": "FOOD",
        "category": "Meieri",
        "default_quantity": Decimal("500.00"),
        "default_unit": "g",
        "default_tags": ["ost", "meieri", "pålegg"],
        "default_metadata": {
            "ingredient_key": "gulost",
            "food_category": "Meieri",
            "perishable": True,
            "allergens": ["melk"],
            "allergens_verified": True,
            "icon": "food",
        },
    },
    {
        "name": "Kjøttdeig",
        "domain": "FOOD",
        "category": "Kjøtt & Fisk",
        "default_quantity": Decimal("400.00"),
        "default_unit": "g",
        "default_tags": ["kjøtt", "middag", "mat"],
        "default_metadata": {
            "ingredient_key": "kjøttdeig",
            "food_category": "Kjøtt & Fisk",
            "perishable": True,
            "allergens": [],
            "allergens_verified": True,
            "icon": "food",
        },
    },
    {
        "name": "Hvetemel",
        "domain": "FOOD",
        "category": "Tørrvarer",
        "default_quantity": Decimal("2.00"),
        "default_unit": "kg",
        "default_tags": ["tørrvarer", "baking", "mel"],
        "default_metadata": {
            "ingredient_key": "hvetemel",
            "food_category": "Tørrvarer",
            "perishable": False,
            "allergens": ["gluten"],
            "allergens_verified": True,
            "restock_threshold": 0.5,
            "icon": "food",
        },
    },
    {
        "name": "Ris",
        "domain": "FOOD",
        "category": "Tørrvarer",
        "default_quantity": Decimal("1.00"),
        "default_unit": "kg",
        "default_tags": ["tørrvarer", "middag"],
        "default_metadata": {
            "ingredient_key": "ris",
            "food_category": "Tørrvarer",
            "perishable": False,
            "allergens": [],
            "allergens_verified": True,
            "icon": "food",
        },
    },
    {
        "name": "Pasta",
        "domain": "FOOD",
        "category": "Tørrvarer",
        "default_quantity": Decimal("500.00"),
        "default_unit": "g",
        "default_tags": ["tørrvarer", "middag"],
        "default_metadata": {
            "ingredient_key": "pasta",
            "food_category": "Tørrvarer",
            "perishable": False,
            "allergens": ["gluten"],
            "allergens_verified": True,
            "icon": "food",
        },
    },
]

_TRANSIENT_ITEM_METADATA_KEYS = {
    "template_id",
    "template_name",
    "last_purchase_price",
    "last_purchase_currency",
    "serial",
}


def _enrich_templates(
    session: Session,
    space_id: uuid.UUID,
    rows: list[ItemTemplate],
) -> list[ItemTemplateOut]:
    if not rows:
        return []
    container_map = _build_container_map(session, space_id)
    result: list[ItemTemplateOut] = []
    for row in rows:
        path, cname = _resolve_container_path(row.preferred_container_id, container_map)
        out = ItemTemplateOut.model_validate(row)
        out.preferred_container_name = cname
        out.preferred_container_path = path
        result.append(out)
    return result


def _validate_preferred_container(
    session: Session,
    space_id: uuid.UUID,
    container_id: uuid.UUID | None,
) -> None:
    if container_id is None:
        return
    exists = session.execute(
        select(Container.id).where(Container.id == container_id, Container.space_id == space_id)
    ).scalar_one_or_none()
    if not exists:
        raise TemplateValidationError(f"Preferred container '{container_id}' not found in space")


def _check_name_conflict(
    session: Session,
    space_id: uuid.UUID,
    name: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    stmt = select(ItemTemplate.id).where(
        ItemTemplate.space_id == space_id,
        func.lower(ItemTemplate.name) == name.strip().lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(ItemTemplate.id != exclude_id)
    if session.execute(stmt).scalar_one_or_none() is not None:
        raise TemplateConflictError(f"Template '{name}' already exists in this space")


def list_item_templates(
    session: Session,
    space_id: uuid.UUID,
    q: str | None = None,
    domain: str | None = None,
    category: str | None = None,
) -> list[ItemTemplateOut]:
    stmt = select(ItemTemplate).where(ItemTemplate.space_id == space_id)
    if domain:
        stmt = stmt.where(ItemTemplate.domain == domain.strip().upper())
    if category:
        stmt = stmt.where(func.lower(ItemTemplate.category) == category.strip().lower())
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                ItemTemplate.name.ilike(needle),
                ItemTemplate.category.ilike(needle),
            )
        )
    stmt = stmt.order_by(ItemTemplate.name.asc())
    rows = list(session.execute(stmt).scalars().all())
    return _enrich_templates(session, space_id, rows)


def create_item_template(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: ItemTemplateCreate,
) -> ItemTemplateOut:
    source_item: Item | None = None
    if payload.from_item_id is not None:
        source_item = session.execute(
            select(Item).where(Item.id == payload.from_item_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if not source_item:
            raise TemplateValidationError(f"Source item '{payload.from_item_id}' not found in space")

    resolved_name = payload.name or (source_item.name if source_item else None)
    if not resolved_name or not resolved_name.strip():
        raise TemplateValidationError("Template name is required")
    resolved_name = resolved_name.strip()

    _check_name_conflict(session, space_id, resolved_name)

    preferred_cid = payload.preferred_container_id
    if preferred_cid is None and source_item is not None:
        preferred_cid = source_item.container_id
    _validate_preferred_container(session, space_id, preferred_cid)

    if source_item is not None:
        default_qty = (
            payload.default_quantity
            if "default_quantity" in payload.model_fields_set
            else Decimal(str(source_item.quantity or "1.00")).quantize(Decimal("0.01"))
        )
        default_unit = (
            payload.default_unit
            if "default_unit" in payload.model_fields_set
            else (source_item.unit or "pcs")
        )
        default_tags = (
            list(payload.default_tags)
            if "default_tags" in payload.model_fields_set
            else list(source_item.tags or [])
        )
        if "default_metadata" in payload.model_fields_set:
            default_meta = dict(payload.default_metadata)
        else:
            raw_meta = dict(source_item.item_metadata or {})
            default_meta = {
                k: v for k, v in raw_meta.items() if k not in _TRANSIENT_ITEM_METADATA_KEYS
            }
    else:
        default_qty = Decimal(str(payload.default_quantity)).quantize(Decimal("0.01"))
        default_unit = payload.default_unit
        default_tags = list(payload.default_tags)
        default_meta = dict(payload.default_metadata)

    resolved_domain = (
        payload.domain
        if "domain" in payload.model_fields_set
        else (source_item.domain if source_item else payload.domain)
    )

    row = ItemTemplate(
        id=uuid.uuid4(),
        space_id=space_id,
        name=resolved_name,
        domain=resolved_domain,
        category=payload.category.strip() if payload.category and payload.category.strip() else None,
        default_quantity=default_qty,
        default_unit=default_unit,
        default_tags=default_tags,
        default_metadata=default_meta,
        preferred_container_id=preferred_cid,
        created_by=actor_id,
    )
    session.add(row)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="ITEM_TEMPLATE_CREATED",
        payload={
            "template_id": str(row.id),
            "name": row.name,
            "domain": row.domain,
            "category": row.category,
            "default_unit": row.default_unit,
            "from_item_id": str(source_item.id) if source_item else None,
        },
    )
    return _enrich_templates(session, space_id, [row])[0]


def update_item_template(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    template_id: uuid.UUID,
    patch: ItemTemplateUpdate,
) -> ItemTemplateOut:
    row = session.execute(
        select(ItemTemplate).where(
            ItemTemplate.id == template_id,
            ItemTemplate.space_id == space_id,
        )
    ).scalar_one_or_none()
    if not row:
        raise TemplateNotFoundError("Item template not found in this space")

    updates = patch.model_dump(exclude_unset=True)
    if not updates:
        return _enrich_templates(session, space_id, [row])[0]

    if "name" in updates and updates["name"] is not None:
        _check_name_conflict(session, space_id, updates["name"], exclude_id=row.id)
        row.name = updates["name"]

    if "preferred_container_id" in updates:
        _validate_preferred_container(session, space_id, updates["preferred_container_id"])
        row.preferred_container_id = updates["preferred_container_id"]

    if "domain" in updates and updates["domain"] is not None:
        row.domain = updates["domain"]
    if "category" in updates:
        raw_cat = updates["category"]
        row.category = raw_cat.strip() if raw_cat and raw_cat.strip() else None
    if "default_quantity" in updates and updates["default_quantity"] is not None:
        row.default_quantity = Decimal(str(updates["default_quantity"])).quantize(Decimal("0.01"))
    if "default_unit" in updates and updates["default_unit"] is not None:
        row.default_unit = updates["default_unit"]
    if "default_tags" in updates and updates["default_tags"] is not None:
        row.default_tags = list(updates["default_tags"])
    if "default_metadata" in updates and updates["default_metadata"] is not None:
        row.default_metadata = dict(updates["default_metadata"])

    session.flush()

    serialized_updates = {
        k: str(v) if isinstance(v, (uuid.UUID, Decimal)) else v
        for k, v in updates.items()
    }
    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="ITEM_TEMPLATE_UPDATED",
        payload={
            "template_id": str(row.id),
            "name": row.name,
            "updates": serialized_updates,
        },
    )
    return _enrich_templates(session, space_id, [row])[0]


def delete_item_template(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    template_id: uuid.UUID,
) -> None:
    row = session.execute(
        select(ItemTemplate).where(
            ItemTemplate.id == template_id,
            ItemTemplate.space_id == space_id,
        )
    ).scalar_one_or_none()
    if not row:
        raise TemplateNotFoundError("Item template not found in this space")

    template_name = row.name
    session.delete(row)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="ITEM_TEMPLATE_DELETED",
        payload={
            "template_id": str(template_id),
            "name": template_name,
        },
    )


def seed_default_item_templates(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    domain: str | None = None,
    allowed_domains: set[str] | None = None,
) -> ItemTemplateSeedOut:
    existing_names = {
        n.strip().lower()
        for n in session.execute(
            select(ItemTemplate.name).where(ItemTemplate.space_id == space_id)
        ).scalars().all()
    }

    target_domain = domain.strip().upper() if domain and domain.strip() else None
    if target_domain == "FOOD":
        candidates = list(FOOD_STARTER_TEMPLATES)
    elif target_domain == "ALL":
        candidates = list(DEFAULT_STARTER_TEMPLATES) + list(FOOD_STARTER_TEMPLATES)
    elif target_domain in ("ASSET", "CONSUMABLE"):
        candidates = [spec for spec in DEFAULT_STARTER_TEMPLATES if spec["domain"] == target_domain]
    else:
        candidates = list(DEFAULT_STARTER_TEMPLATES)

    if allowed_domains is not None:
        candidates = [spec for spec in candidates if spec["domain"] in allowed_domains]

    created_count = 0
    skipped_count = 0

    for spec in candidates:
        if spec["name"].strip().lower() in existing_names:
            skipped_count += 1
            continue
        row = ItemTemplate(
            id=uuid.uuid4(),
            space_id=space_id,
            name=spec["name"],
            domain=spec["domain"],
            category=spec["category"],
            default_quantity=spec["default_quantity"],
            default_unit=spec["default_unit"],
            default_tags=list(spec["default_tags"]),
            default_metadata=dict(spec["default_metadata"]),
            created_by=actor_id,
        )
        session.add(row)
        created_count += 1

    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="ITEM_TEMPLATES_SEEDED",
        payload={
            "created_count": created_count,
            "skipped_count": skipped_count,
        },
    )

    all_templates = list_item_templates(session, space_id)
    if allowed_domains is not None:
        all_templates = [t for t in all_templates if t.domain in allowed_domains]
    return ItemTemplateSeedOut(
        created_count=created_count,
        skipped_count=skipped_count,
        templates=all_templates,
    )
