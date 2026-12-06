"""
WP-04 Stabilization Regression Tests — Resource & Task Transaction Integrity.
Covers: BUG-007, BUG-008, RISK-001 (unit), DISC-004, DISC-005, DISC-012.
"""
from __future__ import annotations

import io
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from PIL import Image
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import get_storage_backend
from app.models.food import MealPlanEntry, Recipe, RecipeIngredient
from app.models.identity import Space, SpaceMembership
from app.models.inventory import Container, Item
from app.models.media import MediaAttachment
from app.models.procurement import ProcurementItem
from app.models.tasks import TaskDefinition, TaskInstance
from app.services.inventory_service import InventoryValidationError, receive_stock_into_item
from app.services.tasks import TaskValidationError, claim_task_instance, complete_task_instance, snooze_task_instance


def _make_container(db_session: Session, space_id: uuid.UUID, name: str = "Kitchen") -> Container:
    c = Container(id=uuid.uuid4(), space_id=space_id, name=name, container_type="LOCATION")
    db_session.add(c)
    db_session.flush()
    return c


# ==============================================================================
# BUG-008 — Procurement PATCH terminal-status guard & duplicate receipt prevention
# ==============================================================================


def test_bug008_procurement_cannot_rewind_received_or_double_receive(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    c = _make_container(db_session, sample_space.id)
    db_session.commit()

    p_res = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        headers=auth_headers,
        json={"title": "Olive Oil", "quantity": 2, "unit": "l", "preferred_container_id": str(c.id)},
    )
    assert p_res.status_code == 201
    pid = p_res.get_json()["id"]

    # First receive succeeds
    r1 = client.post(
        f"/api/spaces/{sample_space.id}/procurement/{pid}/receive",
        headers=auth_headers,
        json={"container_id": str(c.id)},
    )
    assert r1.status_code == 200
    assert r1.get_json()["status"] == "RECEIVED"

    # Second receive fails 400
    r2 = client.post(
        f"/api/spaces/{sample_space.id}/procurement/{pid}/receive",
        headers=auth_headers,
        json={"container_id": str(c.id)},
    )
    assert r2.status_code == 400

    # PATCH trying to rewind RECEIVED -> PURCHASED fails 400 (BUG-008)
    rewind = client.patch(
        f"/api/spaces/{sample_space.id}/procurement/{pid}",
        headers=auth_headers,
        json={"status": "PURCHASED"},
    )
    assert rewind.status_code == 400


# ==============================================================================
# DISC-004 & BUG-007 — FOOD domain guard, double waste, double cook prevention
# ==============================================================================


def test_disc004_and_bug007_food_domain_guard_double_waste_and_double_cook(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    c = _make_container(db_session, sample_space.id)
    asset = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=c.id,
        name="Drill",
        domain="ASSET",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="AVAILABLE",
    )
    food = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=c.id,
        name="Tomatoes",
        domain="FOOD",
        quantity=Decimal("4.00"),
        unit="pcs",
        status="AVAILABLE",
    )
    db_session.add_all([asset, food])
    db_session.commit()

    # Non-food ASSET rejected by all 4 food mutation endpoints (DISC-004)
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/consume",
            headers=auth_headers,
            json={"item_id": str(asset.id), "quantity": 1},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/items/{asset.id}/waste",
            headers=auth_headers,
            json={"waste_all": True, "reason": "EXPIRED"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/items/{asset.id}/open",
            headers=auth_headers,
            json={"opened": True},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/items/{asset.id}/precision",
            headers=auth_headers,
            json={"precision_level": "CONFIRMED"},
        ).status_code
        == 404
    )

    # Double waste on disposed FOOD item rejected (BUG-007)
    w1 = client.post(
        f"/api/spaces/{sample_space.id}/food/items/{food.id}/waste",
        headers=auth_headers,
        json={"waste_all": True, "reason": "EXPIRED"},
    )
    assert w1.status_code == 200
    w2 = client.post(
        f"/api/spaces/{sample_space.id}/food/items/{food.id}/waste",
        headers=auth_headers,
        json={"waste_all": True, "reason": "EXPIRED"},
    )
    assert w2.status_code == 400

    # Double cook on same MealPlanEntry rejected (BUG-007)
    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Pasta",
        base_servings=2,
        created_by=sample_user.id,
    )
    db_session.add(recipe)
    db_session.flush()
    entry = MealPlanEntry(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        recipe_id=recipe.id,
        planned_date=date.today(),
        meal_slot="DINNER",
        servings=2,
        status="PLANNED",
        created_by=sample_user.id,
    )
    db_session.add(entry)
    db_session.commit()

    cook1 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/{recipe.id}/cook",
        headers=auth_headers,
        json={"meal_plan_entry_id": str(entry.id)},
    )
    assert cook1.status_code == 200
    cook2 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/{recipe.id}/cook",
        headers=auth_headers,
        json={"meal_plan_entry_id": str(entry.id)},
    )
    assert cook2.status_code == 400


# ==============================================================================
# DISC-005 — Incompatible units rejected & small conversion never falsy-falls-back
# ==============================================================================


def test_disc005_incompatible_units_rejected_and_small_conversion_no_falsy_fallback(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    c = _make_container(db_session, sample_space.id)
    flour = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=c.id,
        name="Flour",
        domain="FOOD",
        quantity=Decimal("1.00"),
        unit="kg",
        status="AVAILABLE",
    )
    db_session.add(flour)
    db_session.commit()

    # Receiving 500 ml into a kg item MUST raise InventoryValidationError (not become 501.00 kg!)
    with pytest.raises(InventoryValidationError, match="Cannot convert unit"):
        receive_stock_into_item(
            session=db_session,
            space_id=sample_space.id,
            actor_id=sample_user.id,
            item_id=flour.id,
            added_quantity=Decimal("500.00"),
            added_unit="ml",
        )
    db_session.rollback()

    # shop_missing converting 4 g against existing kg procurement item -> 0.01 kg (NOT 4.00 kg!)
    existing_proc = ProcurementItem(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Salt",
        domain="FOOD",
        quantity=Decimal("0.00"),
        unit="kg",
        status="PLANNED",
        created_by=sample_user.id,
    )
    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Soup",
        base_servings=2,
        created_by=sample_user.id,
    )
    db_session.add_all([existing_proc, recipe])
    db_session.flush()
    db_session.add(
        RecipeIngredient(
            id=uuid.uuid4(),
            space_id=sample_space.id,
            recipe_id=recipe.id,
            name="Salt",
            ingredient_key="salt",
            quantity=Decimal("4.00"),
            unit="g",
        )
    )
    db_session.add(
        MealPlanEntry(
            id=uuid.uuid4(),
            space_id=sample_space.id,
            recipe_id=recipe.id,
            planned_date=date.today(),
            meal_slot="DINNER",
            servings=2,
            status="PLANNED",
            created_by=sample_user.id,
        )
    )
    db_session.commit()

    shop_res = client.post(
        f"/api/spaces/{sample_space.id}/meal-plan/shop-missing",
        headers=auth_headers,
        json={"start_date": date.today().isoformat(), "end_date": (date.today() + timedelta(days=1)).isoformat()},
    )
    assert shop_res.status_code == 200
    db_session.expire_all()
    refreshed = db_session.get(ProcurementItem, existing_proc.id)
    assert refreshed.quantity == Decimal("0.01")


# ==============================================================================
# DISC-012 — Media Windows basename stripping & post-commit recipe file cleanup
# ==============================================================================


def test_disc012_media_windows_basename_and_recipe_delete_cleans_storage(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Cake",
        base_servings=4,
        created_by=sample_user.id,
    )
    db_session.add(recipe)
    db_session.commit()

    from app.services.media_service import create_image_attachment

    img_buf = io.BytesIO()
    Image.new("RGB", (8, 8), color="red").save(img_buf, format="PNG")
    att = create_image_attachment(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        raw_bytes=img_buf.getvalue(),
        filename=r"C:\Users\Alice\secret_cake.png",
        recipe_id=recipe.id,
    )
    db_session.commit()
    assert att.original_filename == "secret_cake.png"
    main_rel = att.storage_relpath
    thumb_rel = att.thumb_relpath
    backend = get_storage_backend()
    assert backend.exists(main_rel)

    # Deleting recipe cleans up storage files after commit
    del_res = client.delete(f"/api/spaces/{sample_space.id}/recipes/{recipe.id}", headers=auth_headers)
    assert del_res.status_code == 200
    assert not backend.exists(main_rel)
    if thumb_rel:
        assert not backend.exists(thumb_rel)


# ==============================================================================
# RISK-001 (unit) — Snooze and claim reject closed tasks via atomic update
# ==============================================================================


def test_risk001_snooze_and_claim_reject_closed_task_instances(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    td = TaskDefinition(id=uuid.uuid4(), space_id=sample_space.id, title="Lock Test", base_points=10)
    db_session.add(td)
    db_session.flush()
    inst = TaskInstance(id=uuid.uuid4(), space_id=sample_space.id, task_def_id=td.id, status="OPEN")
    db_session.add(inst)
    db_session.commit()

    complete_task_instance(db_session, sample_space.id, inst.id, actor_id=sample_user.id)
    db_session.commit()

    with pytest.raises(TaskValidationError):
        snooze_task_instance(db_session, sample_space.id, inst.id, actor_id=sample_user.id, snooze_minutes=60)

    with pytest.raises(TaskValidationError):
        claim_task_instance(db_session, sample_space.id, inst.id, actor_id=sample_user.id)
