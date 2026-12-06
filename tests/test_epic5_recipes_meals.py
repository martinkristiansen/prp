import os
import uuid
from datetime import date, timedelta
from decimal import Decimal

from alembic import command
from alembic.config import Config
from flask.testing import FlaskClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.models import (
    Container,
    Event,
    Item,
    ItemTemplate,
    MealPlanEntry,
    ProcurementItem,
    Recipe,
    Role,
    Space,
    TaskDefinition,
    TaskInstance,
    SpaceMembership,
)
from tests.helpers import create_test_member
from app.services.unit_service import convert_quantity


def test_alembic_008_recipes_meal_mvp_upgrade_downgrade(tmp_path, monkeypatch):
    db_file = tmp_path / "alembic_epic5_verify.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(project_root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(project_root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "head")
    eng = create_engine(db_url)
    insp = inspect(eng)
    tables = set(insp.get_table_names())
    assert {"recipes", "recipe_ingredients", "meal_plan_entries"}.issubset(tables)

    command.downgrade(cfg, "007_food_inventory_lifecycle")
    tables_down = set(inspect(eng).get_table_names())
    assert "recipes" not in tables_down
    assert "recipe_ingredients" not in tables_down
    assert "meal_plan_entries" not in tables_down
    assert "domain" in {c["name"] for c in inspect(eng).get_columns("items")}

    command.upgrade(cfg, "head")
    assert {"recipes", "recipe_ingredients", "meal_plan_entries"}.issubset(set(inspect(eng).get_table_names()))
    eng.dispose()


def test_recipe_p1_quick_capture_seed_and_spoon_units(
    client: FlaskClient,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    # 1. Cooking spoon unit conversions in exact Decimal
    assert convert_quantity(Decimal("3.00"), "ts", "ml") == Decimal("15.00")
    assert convert_quantity(Decimal("2.00"), "ss", "ml") == Decimal("30.00")
    assert convert_quantity(Decimal("5.00"), "dl", "l") == Decimal("0.50")

    # 2. P1 Quick Capture: title-only creation
    res_p1 = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={"title": "Rask tomatsuppe"},
        headers=auth_headers,
    )
    assert res_p1.status_code == 201
    p1 = res_p1.get_json()
    assert p1["title"] == "Rask tomatsuppe"
    assert p1["base_servings"] == 4
    assert p1["prep_minutes"] == 20
    assert p1["knowledge_status"] == "DRAFT"
    assert p1["allergen_verification_state"] == "INCOMPLETE"
    assert p1["can_cook_now"] is False

    # 3. Idempotent Norwegian starter recipe seed (also ensures FOOD starter templates)
    res_seed1 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/seed",
        json={},
        headers=auth_headers,
    )
    assert res_seed1.status_code == 200
    assert res_seed1.get_json()["created_count"] == 7

    res_seed2 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/seed",
        json={},
        headers=auth_headers,
    )
    assert res_seed2.status_code == 200
    assert res_seed2.get_json()["created_count"] == 0
    assert res_seed2.get_json()["skipped_count"] == 7


def test_scaling_stock_classification_and_expiring_priority(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    fridge = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="CONTAINER")
    db_session.add(fridge)
    db_session.commit()

    soon = (date.today() + timedelta(days=1)).isoformat()

    # Melk: CONFIRMED 0.5 l (= 5 dl) expiring tomorrow
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
            json={
                "name": "Melk",
                "domain": "FOOD",
                "quantity": 0.5,
                "unit": "l",
                "precision_level": "CONFIRMED",
                "item_metadata": {
                    "ingredient_key": "melk",
                    "expiry_date": soon,
                    "allergens": ["melk"],
                    "allergens_verified": True,
                },
            },
            headers=auth_headers,
        ).status_code
        == 201
    )
    # Egg: AVAILABLE_ONLY -> UNCERTAIN status in recipe matching
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
            json={
                "name": "Egg",
                "domain": "FOOD",
                "quantity": 1,
                "unit": "stk",
                "precision_level": "AVAILABLE_ONLY",
                "item_metadata": {
                    "ingredient_key": "egg",
                    "allergens": ["egg"],
                    "allergens_verified": True,
                },
            },
            headers=auth_headers,
        ).status_code
        == 201
    )
    # Gulost: CONFIRMED 50 g (recipe needs 100 g -> PARTIAL)
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
            json={
                "name": "Gulost",
                "domain": "FOOD",
                "quantity": 50,
                "unit": "g",
                "precision_level": "CONFIRMED",
                "item_metadata": {
                    "ingredient_key": "gulost",
                    "allergens": ["melk"],
                    "allergens_verified": True,
                },
            },
            headers=auth_headers,
        ).status_code
        == 201
    )

    # Recipe testing all 4 statuses: Melk (3 dl -> AVAILABLE), Egg (2 stk -> UNCERTAIN),
    # Gulost (100 g -> PARTIAL), Hvetemel (200 g -> MISSING)
    res_rec = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={
            "title": "Testpanne",
            "base_servings": 2,
            "prep_minutes": 15,
            "ingredients": [
                {"name": "Melk", "ingredient_key": "melk", "quantity": 3, "unit": "dl"},
                {"name": "Egg", "ingredient_key": "egg", "quantity": 2, "unit": "stk"},
                {"name": "Gulost", "ingredient_key": "gulost", "quantity": 100, "unit": "g"},
                {"name": "Hvetemel", "ingredient_key": "hvetemel", "quantity": 200, "unit": "g"},
            ],
        },
        headers=auth_headers,
    )
    assert res_rec.status_code == 201
    rec_id = res_rec.get_json()["id"]

    res_base = client.get(f"/api/spaces/{sample_space.id}/recipes/{rec_id}", headers=auth_headers)
    assert res_base.status_code == 200
    b = res_base.get_json()
    by_key = {i["ingredient_key"]: i for i in b["ingredients"]}
    assert by_key["melk"]["stock_status"] == "AVAILABLE"
    assert by_key["egg"]["stock_status"] == "UNCERTAIN"
    assert by_key["gulost"]["stock_status"] == "PARTIAL"
    assert Decimal(str(by_key["gulost"]["missing_quantity"])) == Decimal("50.00")
    assert by_key["hvetemel"]["stock_status"] == "MISSING"
    assert b["expiring_lots_used_count"] == 1
    assert b["can_cook_now"] is False

    # Scale 2 -> 4 servings: Melk 3 dl -> 6 dl (exceeds 5 dl in fridge -> PARTIAL)
    res_scaled = client.get(
        f"/api/spaces/{sample_space.id}/recipes/{rec_id}?servings=4",
        headers=auth_headers,
    )
    assert res_scaled.status_code == 200
    s = res_scaled.get_json()
    assert s["target_servings"] == 4
    s_by_key = {i["ingredient_key"]: i for i in s["ingredients"]}
    assert Decimal(str(s_by_key["melk"]["scaled_quantity"])) == Decimal("6.00")
    assert s_by_key["melk"]["stock_status"] == "PARTIAL"
    assert Decimal(str(s_by_key["melk"]["missing_quantity"])) == Decimal("1.00")


def test_hard_allergen_safety_invariant(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    pantry = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Tørrvareskap", container_type="CONTAINER")
    db_session.add(pantry)
    db_session.commit()

    # Verified allergen-free Ris
    ris_tpl = ItemTemplate(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Ris",
        domain="FOOD",
        default_quantity=Decimal("1.00"),
        default_unit="kg",
        default_metadata={"ingredient_key": "ris", "allergens": [], "allergens_verified": True},
    )
    # Unverified Kryddermix
    unverified_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=pantry.id,
        name="Ukjent krydder",
        domain="FOOD",
        quantity=Decimal("100.00"),
        unit="g",
        item_metadata={"ingredient_key": "krydder"},
    )
    # Verified dairy item
    cream_tpl = ItemTemplate(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Fløte",
        domain="FOOD",
        default_quantity=Decimal("3.00"),
        default_unit="dl",
        default_metadata={"ingredient_key": "fløte", "allergens": ["melk"], "allergens_verified": True},
    )
    db_session.add_all([ris_tpl, unverified_item, cream_tpl])
    db_session.commit()

    # 1. Verified dairy-free recipe
    r_safe = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={
            "title": "Kokt ris (trygg)",
            "ingredients": [
                {"name": "Ris", "ingredient_key": "ris", "template_id": str(ris_tpl.id), "quantity": 200, "unit": "g"}
            ],
        },
        headers=auth_headers,
    ).get_json()
    assert r_safe["allergen_verification_state"] == "VERIFIED"
    assert r_safe["known_allergens"] == []

    # 2. Recipe containing unverified ingredient -> INCOMPLETE
    r_unknown = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={
            "title": "Krydret ris (uverifisert)",
            "ingredients": [
                {"name": "Ris", "ingredient_key": "ris", "template_id": str(ris_tpl.id), "quantity": 200, "unit": "g"},
                {"name": "Ukjent krydder", "ingredient_key": "krydder", "quantity": 5, "unit": "g"},
            ],
        },
        headers=auth_headers,
    ).get_json()
    assert r_unknown["allergen_verification_state"] == "INCOMPLETE"

    # 3. Verified recipe containing melk
    r_dairy = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={
            "title": "Risgrøt med fløte",
            "ingredients": [
                {"name": "Ris", "ingredient_key": "ris", "template_id": str(ris_tpl.id), "quantity": 200, "unit": "g"},
                {"name": "Fløte", "ingredient_key": "fløte", "template_id": str(cream_tpl.id), "quantity": 1, "unit": "dl"},
            ],
        },
        headers=auth_headers,
    ).get_json()
    assert r_dairy["allergen_verification_state"] == "VERIFIED"
    assert "melk" in r_dairy["known_allergens"]

    # 4. Empty-ingredient P1 recipe -> INCOMPLETE
    r_empty = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={"title": "Tom skisseoppskrift"},
        headers=auth_headers,
    ).get_json()
    assert r_empty["allergen_verification_state"] == "INCOMPLETE"

    # Excluding 'melk' must exclude dairy, unverified, and empty recipes
    res_filtered = client.get(
        f"/api/spaces/{sample_space.id}/recipes?exclude_allergens=melk",
        headers=auth_headers,
    )
    assert res_filtered.status_code == 200
    titles = [r["title"] for r in res_filtered.get_json()]
    assert titles == ["Kokt ris (trygg)"]


def test_idempotent_shopping_list_bridge_recipe_and_meal_plan(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    fridge = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="CONTAINER")
    db_session.add(fridge)
    db_session.commit()

    # Available Melk (2 dl confirmed), Egg (AVAILABLE_ONLY), missing Hvetemel
    client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={
            "name": "Melk",
            "domain": "FOOD",
            "quantity": 2,
            "unit": "dl",
            "precision_level": "CONFIRMED",
            "item_metadata": {"ingredient_key": "melk"},
        },
        headers=auth_headers,
    )
    client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={
            "name": "Egg",
            "domain": "FOOD",
            "quantity": 1,
            "unit": "stk",
            "precision_level": "AVAILABLE_ONLY",
            "item_metadata": {"ingredient_key": "egg"},
        },
        headers=auth_headers,
    )

    rec = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={
            "title": "Pannekaker",
            "base_servings": 4,
            "ingredients": [
                {"name": "Melk", "ingredient_key": "melk", "quantity": 5, "unit": "dl"},
                {"name": "Egg", "ingredient_key": "egg", "quantity": 4, "unit": "stk"},
                {"name": "Hvetemel", "ingredient_key": "hvetemel", "quantity": 300, "unit": "g"},
            ],
        },
        headers=auth_headers,
    ).get_json()

    # First shop-missing queues Melk (3 dl delta) and Hvetemel (300 g), skipping AVAILABLE_ONLY Egg
    res1 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/{rec['id']}/shop-missing",
        json={},
        headers=auth_headers,
    )
    assert res1.status_code == 200
    s1 = res1.get_json()
    assert s1["created_count"] == 2
    by_title = {it["title"]: it for it in s1["items"]}
    assert Decimal(str(by_title["Melk"]["quantity"])) == Decimal("3.00")
    assert by_title["Melk"]["source"] == "MEAL_PLAN"
    assert by_title["Melk"]["domain"] == "FOOD"
    assert Decimal(str(by_title["Hvetemel"]["quantity"])) == Decimal("300.00")
    assert "Egg" not in by_title

    # Second identical call is idempotent
    res2 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/{rec['id']}/shop-missing",
        json={},
        headers=auth_headers,
    )
    assert res2.status_code == 200
    s2 = res2.get_json()
    assert s2["created_count"] == 0
    assert s2["updated_count"] == 0

    # MealPlan aggregation across 2 days: 2x Pannekaker = 10 dl Melk - 2 dl in fridge = 8 dl net missing
    client.post(
        f"/api/spaces/{sample_space.id}/meal-plan",
        json={"planned_date": "2026-12-02", "recipe_id": rec["id"], "servings": 4},
        headers=auth_headers,
    )
    client.post(
        f"/api/spaces/{sample_space.id}/meal-plan",
        json={"planned_date": "2026-12-03", "recipe_id": rec["id"], "servings": 4},
        headers=auth_headers,
    )
    res_mp_shop = client.post(
        f"/api/spaces/{sample_space.id}/meal-plan/shop-missing",
        json={},
        headers=auth_headers,
    )
    assert res_mp_shop.status_code == 200
    mp_s = res_mp_shop.get_json()
    assert mp_s["created_count"] == 0
    assert mp_s["updated_count"] == 2
    mp_by_title = {it["title"]: it for it in mp_s["items"]}
    assert Decimal(str(mp_by_title["Melk"]["quantity"])) == Decimal("8.00")
    assert Decimal(str(mp_by_title["Hvetemel"]["quantity"])) == Decimal("600.00")


def test_cook_recipe_fefo_leftover_kcs_and_task_bridge(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    fridge = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="CONTAINER")
    db_session.add(fridge)
    db_session.commit()

    soon = (date.today() + timedelta(days=1)).isoformat()
    later = (date.today() + timedelta(days=7)).isoformat()

    lot_old = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={
            "name": "Melk",
            "domain": "FOOD",
            "quantity": 3,
            "unit": "dl",
            "item_metadata": {
                "ingredient_key": "melk",
                "expiry_date": soon,
                "allergens": ["melk"],
                "allergens_verified": True,
            },
        },
        headers=auth_headers,
    ).get_json()

    lot_new = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={
            "name": "Melk",
            "domain": "FOOD",
            "quantity": 1,
            "unit": "l",
            "item_metadata": {
                "ingredient_key": "melk",
                "expiry_date": later,
                "allergens": ["melk"],
                "allergens_verified": True,
            },
        },
        headers=auth_headers,
    ).get_json()

    rec = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={
            "title": "Vafler",
            "base_servings": 4,
            "prep_minutes": 25,
            "steps": ["Visp røre", "Stek vafler"],
            "ingredients": [
                {"name": "Melk", "ingredient_key": "melk", "quantity": 5, "unit": "dl"},
            ],
        },
        headers=auth_headers,
    ).get_json()

    mp = client.post(
        f"/api/spaces/{sample_space.id}/meal-plan",
        json={"planned_date": date.today().isoformat(), "recipe_id": rec["id"], "servings": 4},
        headers=auth_headers,
    ).get_json()

    # Cook with FEFO deduction + Leftover + Experience Note + MealPlan completion
    res_cook = client.post(
        f"/api/spaces/{sample_space.id}/recipes/{rec['id']}/cook",
        json={
            "servings": 4,
            "meal_plan_entry_id": mp["id"],
            "new_experience_note": "La røren svelle 15 min",
            "mark_verified": True,
            "create_leftover": True,
            "leftover_quantity": 2,
            "leftover_unit": "porsjon",
        },
        headers=auth_headers,
    )
    assert res_cook.status_code == 200
    cook_data = res_cook.get_json()

    # Oldest 3 dl lot consumed completely, newer 1 l lot reduced by 0.2 l (= 0.80 l left)
    changes_by_id = {c["item_id"]: c for c in cook_data["lot_changes"]}
    assert changes_by_id[lot_old["id"]]["status"] == "CONSUMED"
    assert Decimal(str(changes_by_id[lot_old["id"]]["remaining_quantity"])) == Decimal("0.00")
    assert Decimal(str(changes_by_id[lot_new["id"]]["remaining_quantity"])) == Decimal("0.80")

    # Recipe stats & KCS updated
    assert cook_data["recipe"]["times_cooked"] == 1
    assert cook_data["recipe"]["knowledge_status"] == "VERIFIED"
    assert "La røren svelle 15 min" in cook_data["recipe"]["experience_notes"]

    # Leftover lot created with FOOD domain & +3d expiry
    lo = cook_data["leftover_item"]
    assert lo is not None
    assert lo["domain"] == "FOOD"
    assert lo["name"] == "Rester: Vafler"
    assert lo["item_metadata"]["expiry_date"] == (date.today() + timedelta(days=3)).isoformat()

    # Meal plan entry marked COOKED
    mp_list = client.get(f"/api/spaces/{sample_space.id}/meal-plan", headers=auth_headers).get_json()
    assert mp_list[0]["status"] == "COOKED"

    # Task & KCS bridge (without subtyping TaskDefinition)
    res_task1 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/{rec['id']}/create-task",
        json={},
        headers=auth_headers,
    )
    assert res_task1.status_code == 200
    t1 = res_task1.get_json()
    assert t1["created_definition"] is True
    assert t1["created_instance"] is True
    assert t1["task_title"] == "Lag mat: Vafler"

    # Second call reuses linked definition and open instance
    res_task2 = client.post(
        f"/api/spaces/{sample_space.id}/recipes/{rec['id']}/create-task",
        json={},
        headers=auth_headers,
    )
    assert res_task2.status_code == 200
    t2 = res_task2.get_json()
    assert t2["created_definition"] is False
    assert t2["created_instance"] is False
    assert t2["task_instance_id"] == t1["task_instance_id"]

    # Append-only RECIPE_COOKED event recorded
    events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id, Event.event_type == "RECIPE_COOKED")
    ).scalars().all()
    assert len(events) == 1


def test_epic5_space_isolation_and_viewer_rbac(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    other_space = Space(id=uuid.uuid4(), name="Other Kitchen")
    db_session.add(other_space)
    db_session.flush()

    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    other_owner_role = Role(id=uuid.uuid4(), space_id=other_space.id, name="OWNER")
    db_session.add_all([viewer_role, other_owner_role])
    db_session.flush()

    viewer = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-epic5-viewer",
        email="epic5-viewer@example.com",
    )
    other_owner = create_test_member(
        db_session,
        space_id=other_space.id,
        role_id=other_owner_role.id,
        subject_id="sub-epic5-other-owner",
        email="epic5-other@example.com",
    )
    db_session.commit()

    rec = client.post(
        f"/api/spaces/{sample_space.id}/recipes",
        json={"title": "Hemmelig oppskrift"},
        headers=auth_headers,
    ).get_json()

    mp = client.post(
        f"/api/spaces/{sample_space.id}/meal-plan",
        json={"planned_date": "2026-12-05", "recipe_id": rec["id"], "servings": 2},
        headers=auth_headers,
    ).get_json()

    viewer_headers = {
        "X-PRP-Proxy-Secret": auth_headers["X-PRP-Proxy-Secret"],
        "Remote-User": viewer.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    other_headers = {
        "X-PRP-Proxy-Secret": auth_headers["X-PRP-Proxy-Secret"],
        "Remote-User": other_owner.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    # VIEWER read allowed, mutations blocked with 403
    assert client.get(f"/api/spaces/{sample_space.id}/recipes", headers=viewer_headers).status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/meal-plan", headers=viewer_headers).status_code == 200
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/recipes",
            json={"title": "Blocked"},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/recipes/{rec['id']}/cook",
            json={},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/meal-plan",
            json={"planned_date": "2026-12-05", "custom_title": "Blocked"},
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # Cross-space isolation returns 404
    assert client.get(f"/api/spaces/{other_space.id}/recipes/{rec['id']}", headers=other_headers).status_code == 404
    assert (
        client.patch(
            f"/api/spaces/{other_space.id}/recipes/{rec['id']}",
            json={"title": "Hacked"},
            headers=other_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/spaces/{other_space.id}/recipes/{rec['id']}/cook",
            json={},
            headers=other_headers,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/spaces/{other_space.id}/meal-plan/{mp['id']}",
            json={"status": "SKIPPED"},
            headers=other_headers,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/spaces/{other_space.id}/meal-plan/{mp['id']}",
            headers=other_headers,
        ).status_code
        == 404
    )


def test_dev_sqlite_bootstrap_upgrades_legacy_db_preserving_data(tmp_path):
    """
    Verifies that bootstrap_database upgrades a pre-EPIC-3 SQLite DB (e.g. legacy prp_dev.db
    with NOT NULL task_resource_requirements.resource_id and missing newer tables/columns)
    to support EPIC 3-5 without losing existing rewards, items, or task requirements.
    """
    from app.database import bootstrap_database

    db_file = tmp_path / "legacy_prp_dev.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    # Build a legacy schema stamped at 004_task_system / 003_data_integrity style
    cfg = Config(os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "alembic.ini"))
    cfg.set_main_option(
        "script_location",
        os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "migrations"),
    )
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "004_task_system")

    eng = create_engine(db_url)
    sid = str(uuid.uuid4())
    rid = str(uuid.uuid4())
    uid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    iid = str(uuid.uuid4())
    tdid = str(uuid.uuid4())
    trrid = str(uuid.uuid4())
    rlid = str(uuid.uuid4())

    from sqlalchemy import text

    with eng.connect() as conn:
        conn.execute(text("INSERT INTO spaces (id, name) VALUES (:id, :name)"), {"id": sid, "name": "Dogfood"})
        conn.execute(
            text("INSERT INTO roles (id, space_id, name) VALUES (:id, :sid, 'OWNER')"),
            {"id": rid, "sid": sid},
        )
        conn.execute(
            text(
                "INSERT INTO users (id, space_id, role_id, subject_id, email) "
                "VALUES (:id, :sid, :rid, 'dev-owner', 'dev@prp.local')"
            ),
            {"id": uid, "sid": sid, "rid": rid},
        )
        conn.execute(
            text(
                "INSERT INTO containers (id, space_id, name, container_type) "
                "VALUES (:id, :sid, 'Bod', 'LOCATION')"
            ),
            {"id": cid, "sid": sid},
        )
        conn.execute(
            text(
                "INSERT INTO items (id, space_id, container_id, name, quantity, unit, status, tags, metadata) "
                "VALUES (:id, :sid, :cid, 'Drill', 1, 'pcs', 'AVAILABLE', '[]', '{}')"
            ),
            {"id": iid, "sid": sid, "cid": cid},
        )
        conn.execute(
            text(
                "INSERT INTO task_definitions (id, space_id, title, estimated_minutes, difficulty_weight, "
                "base_points, knowledge_status, knowledge_content, default_assignment_mode, is_archived) "
                "VALUES (:id, :sid, 'Vedlikehold', 15, 1, 10, 'DRAFT', '{}', 'BOUNTY_POOL', 0)"
            ),
            {"id": tdid, "sid": sid},
        )
        conn.execute(
            text(
                "INSERT INTO task_resource_requirements (id, space_id, task_def_id, resource_id, quantity_needed, is_consumable) "
                "VALUES (:id, :sid, :tdid, :rid, 1, 1)"
            ),
            {"id": trrid, "sid": sid, "tdid": tdid, "rid": iid},
        )
        conn.execute(
            text(
                "INSERT INTO reward_ledger (id, space_id, member_id, points_delta, reason) "
                "VALUES (:id, :sid, :uid, 171, 'Dogfooding')"
            ),
            {"id": rlid, "sid": sid, "uid": uid},
        )
        conn.commit()

    # Confirm resource_id starts as NOT NULL
    pre_trr = {c["name"]: c for c in inspect(eng).get_columns("task_resource_requirements")}
    assert pre_trr["resource_id"]["nullable"] is False

    # Run dev bootstrap_database on this legacy DB
    bootstrap_database(eng, is_production=False, space_id=uuid.UUID(sid))

    insp_after = inspect(eng)
    assert {"recipes", "recipe_ingredients", "meal_plan_entries", "procurement_items", "item_templates"}.issubset(
        set(insp_after.get_table_names())
    )
    post_items = {c["name"] for c in insp_after.get_columns("items")}
    assert {"domain", "template_id", "precision_level"}.issubset(post_items)

    post_trr = {c["name"]: c for c in insp_after.get_columns("task_resource_requirements")}
    assert post_trr["resource_id"]["nullable"] is True
    assert {"template_id", "ingredient_key", "unit"}.issubset(post_trr.keys())

    # Existing dogfooding data intact
    with eng.connect() as conn:
        pts = conn.execute(
            text("SELECT SUM(points_delta) FROM reward_ledger WHERE space_id = :sid"), {"sid": sid}
        ).scalar_one()
        assert pts == 171
        item_name = conn.execute(
            text("SELECT name FROM items WHERE id = :id"), {"id": iid}
        ).scalar_one()
        assert item_name == "Drill"
        req_count = conn.execute(
            text("SELECT COUNT(*) FROM task_resource_requirements WHERE id = :id"), {"id": trrid}
        ).scalar_one()
        assert req_count == 1
        # Verify inserting a generic ingredient requirement (resource_id=NULL) now succeeds
        conn.execute(
            text(
                "INSERT INTO task_resource_requirements "
                "(id, space_id, task_def_id, resource_id, ingredient_key, unit, quantity_needed, is_consumable) "
                "VALUES (:id, :sid, :tdid, NULL, 'melk', 'dl', 5.00, 1)"
            ),
            {"id": str(uuid.uuid4()), "sid": sid, "tdid": tdid},
        )
        conn.commit()
    eng.dispose()

