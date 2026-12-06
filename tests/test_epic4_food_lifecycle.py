import os
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest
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
    ProcurementItem,
    Role,
    Space,
    TaskDefinition,
    TaskInstance,
    SpaceMembership,
)
from tests.helpers import create_test_member


def test_alembic_007_food_inventory_lifecycle_upgrade_downgrade(tmp_path, monkeypatch):
    db_file = tmp_path / "alembic_epic4_verify.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(project_root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(project_root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "head")
    eng = create_engine(db_url)
    insp = inspect(eng)

    item_cols = {c["name"] for c in insp.get_columns("items")}
    assert {"domain", "template_id", "precision_level"}.issubset(item_cols)

    trr_cols = {c["name"]: c for c in insp.get_columns("task_resource_requirements")}
    assert {"template_id", "ingredient_key", "unit"}.issubset(trr_cols.keys())
    assert trr_cols["resource_id"]["nullable"] is True

    proc_cols = {c["name"] for c in insp.get_columns("procurement_items")}
    assert {"domain", "template_id"}.issubset(proc_cols)

    command.downgrade(cfg, "006_item_templates")
    insp_down = inspect(eng)
    item_cols_down = {c["name"] for c in insp_down.get_columns("items")}
    assert "domain" not in item_cols_down
    assert "precision_level" not in item_cols_down
    assert "item_templates" in set(insp_down.get_table_names())

    command.downgrade(cfg, "005_procurement_restock")
    assert "item_templates" not in set(inspect(eng).get_table_names())

    command.upgrade(cfg, "head")
    assert "domain" in {c["name"] for c in inspect(eng).get_columns("items")}
    eng.dispose()


def test_p1_quick_capture_and_search_domain_noise_separation(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    garage = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Garasje", container_type="LOCATION")
    fridge = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="CONTAINER")
    db_session.add_all([garage, fridge])
    db_session.commit()

    # 1. P1 1-field Quick Capture works unchanged for both asset and food
    res_tool = client.post(
        f"/api/spaces/{sample_space.id}/containers/{garage.id}/items",
        json={"name": "Multimeter"},
        headers=auth_headers,
    )
    assert res_tool.status_code == 201
    assert res_tool.get_json()["domain"] == "ASSET"

    res_milk = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={"name": "Melk", "domain": "FOOD"},
        headers=auth_headers,
    )
    assert res_milk.status_code == 201
    milk_data = res_milk.get_json()
    assert milk_data["domain"] == "FOOD"
    assert milk_data["precision_level"] == "CONFIRMED"

    # 2. Search excluding FOOD protects "Find My Stuff"
    res_non_food = client.get(
        f"/api/spaces/{sample_space.id}/items/search?exclude_domain=FOOD",
        headers=auth_headers,
    )
    assert res_non_food.status_code == 200
    names_non_food = {i["name"] for i in res_non_food.get_json()}
    assert "Multimeter" in names_non_food
    assert "Melk" not in names_non_food

    # 3. Search filtering to FOOD returns only FOOD
    res_food_only = client.get(
        f"/api/spaces/{sample_space.id}/items/search?domain=FOOD",
        headers=auth_headers,
    )
    assert res_food_only.status_code == 200
    assert [i["name"] for i in res_food_only.get_json()] == ["Melk"]

    # 4. Unfiltered search remains backward-compatible
    res_all = client.get(
        f"/api/spaces/{sample_space.id}/items/search",
        headers=auth_headers,
    )
    assert res_all.status_code == 200
    assert {i["name"] for i in res_all.get_json()} == {"Multimeter", "Melk"}


def test_multilot_fefo_consumption_unit_conversion_and_aggregate_restock(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    res_boot = client.post(
        f"/api/spaces/{sample_space.id}/food/bootstrap-locations",
        json={"seed_food_templates": True},
        headers=auth_headers,
    )
    assert res_boot.status_code == 200
    boot_data = res_boot.get_json()
    assert boot_data["templates_seeded"] == 8
    fridge_id = next(l["id"] for l in boot_data["locations"] if l["name"] == "Kjøleskap")

    milk_tpl = db_session.execute(
        select(ItemTemplate).where(
            ItemTemplate.space_id == sample_space.id,
            ItemTemplate.name == "Melk",
        )
    ).scalar_one()

    exp_soon = (date.today() + timedelta(days=2)).isoformat()
    exp_later = (date.today() + timedelta(days=8)).isoformat()

    # Create Carton A (expiring in 2 days, opened) and Carton B (expiring in 8 days)
    res_a = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge_id}/items",
        json={
            "name": "Tine Lettmelk",
            "domain": "FOOD",
            "template_id": str(milk_tpl.id),
            "quantity": 1,
            "unit": "l",
            "item_metadata": {
                "expiry_date": exp_soon,
                "opened": True,
                "opened_at": date.today().isoformat(),
                "restock_threshold": 0.5,
                "allergens": ["melk"],
                "allergens_verified": True,
            },
        },
        headers=auth_headers,
    )
    assert res_a.status_code == 201
    carton_a_id = res_a.get_json()["id"]

    res_b = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge_id}/items",
        json={
            "name": "Tine Lettmelk",
            "domain": "FOOD",
            "template_id": str(milk_tpl.id),
            "quantity": 1,
            "unit": "l",
            "item_metadata": {
                "expiry_date": exp_later,
                "opened": False,
                "restock_threshold": 0.5,
                "allergens": ["melk"],
                "allergens_verified": True,
            },
        },
        headers=auth_headers,
    )
    assert res_b.status_code == 201
    carton_b_id = res_b.get_json()["id"]

    # 1. Deduct 300 ml via generic FEFO -> only Carton A decreases (0.70 l)
    res_c1 = client.post(
        f"/api/spaces/{sample_space.id}/food/consume",
        json={"template_id": str(milk_tpl.id), "quantity": 300, "unit": "ml"},
        headers=auth_headers,
    )
    assert res_c1.status_code == 200
    c1 = res_c1.get_json()
    assert len(c1["lots_updated"]) == 1
    assert c1["lots_updated"][0]["item_id"] == carton_a_id
    assert Decimal(str(c1["lots_updated"][0]["remaining_quantity"])) == Decimal("0.70")
    assert c1["restock_suggested"] is False

    # 2. Deduct 800 ml via FEFO -> depletes Carton A (0.00 -> CONSUMED) and takes 100 ml from Carton B (0.90 l).
    # Aggregate remaining is 0.90 l > 0.50 l threshold -> NO premature restock suggestion!
    res_c2 = client.post(
        f"/api/spaces/{sample_space.id}/food/consume",
        json={"template_id": str(milk_tpl.id), "quantity": 800, "unit": "ml"},
        headers=auth_headers,
    )
    assert res_c2.status_code == 200
    c2 = res_c2.get_json()
    assert len(c2["lots_updated"]) == 2
    assert c2["lots_updated"][0]["status"] == "CONSUMED"
    assert Decimal(str(c2["lots_updated"][1]["remaining_quantity"])) == Decimal("0.90")
    assert c2["restock_suggested"] is False

    suggestions_mid = db_session.execute(
        select(ProcurementItem).where(ProcurementItem.space_id == sample_space.id)
    ).scalars().all()
    assert len(suggestions_mid) == 0

    # 3. Deduct 500 ml -> Carton B drops to 0.40 l <= 0.50 l threshold -> 1 SUGGESTED restock created!
    res_c3 = client.post(
        f"/api/spaces/{sample_space.id}/food/consume",
        json={"template_id": str(milk_tpl.id), "quantity": 500, "unit": "ml"},
        headers=auth_headers,
    )
    assert res_c3.status_code == 200
    assert res_c3.get_json()["restock_suggested"] is True

    suggestions_after = db_session.execute(
        select(ProcurementItem).where(
            ProcurementItem.space_id == sample_space.id,
            ProcurementItem.status == "SUGGESTED",
        )
    ).scalars().all()
    assert len(suggestions_after) == 1
    assert suggestions_after[0].domain == "FOOD"
    assert suggestions_after[0].template_id == milk_tpl.id

    # 4. Receiving purchased food with a new expiry_date splits into a new sibling lot instead of overwriting Carton B
    sugg_id = str(suggestions_after[0].id)
    exp_fresh = (date.today() + timedelta(days=14)).isoformat()
    res_trip = client.post(
        f"/api/spaces/{sample_space.id}/procurement/complete-trip",
        json={
            "item_ids": [sugg_id],
            "store_name": "Meny",
            "auto_receive": True,
            "item_overrides": [
                {
                    "procurement_item_id": sugg_id,
                    "quantity": 1,
                    "expiry_date": exp_fresh,
                }
            ],
        },
        headers=auth_headers,
    )
    assert res_trip.status_code == 200
    assert res_trip.get_json()["received_count"] == 1

    res_ov = client.get(
        f"/api/spaces/{sample_space.id}/food/overview",
        headers=auth_headers,
    )
    assert res_ov.status_code == 200
    ov = res_ov.get_json()
    melk_group = next(g for g in ov["ingredient_groups"] if g["ingredient_key"] == "melk")
    assert melk_group["lot_count"] == 2
    assert Decimal(str(melk_group["total_quantity"])) == Decimal("1.40")


def test_precision_levels_allergen_safety_invariant_and_food_waste(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    fridge = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="CONTAINER")
    db_session.add(fridge)
    db_session.commit()

    # Unknown allergen metadata -> MUST be UNKNOWN (never safe)
    res_mystery = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={"name": "Umerket saus", "domain": "FOOD", "precision_level": "UNCONFIRMED"},
        headers=auth_headers,
    )
    assert res_mystery.status_code == 201
    mystery_id = res_mystery.get_json()["id"]

    # Declared allergens without verification -> DECLARED_UNVERIFIED
    res_cheese = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={
            "name": "Norvegia",
            "domain": "FOOD",
            "precision_level": "ESTIMATED",
            "quantity": 1,
            "unit": "stk",
            "item_metadata": {"allergens": ["melk"], "estimated_percent": 40},
        },
        headers=auth_headers,
    )
    assert res_cheese.status_code == 201
    cheese_id = res_cheese.get_json()["id"]

    # Explicitly verified free of allergens -> VERIFIED_NONE
    res_rice = client.post(
        f"/api/spaces/{sample_space.id}/containers/{fridge.id}/items",
        json={
            "name": "Basmatiris",
            "domain": "FOOD",
            "precision_level": "AVAILABLE_ONLY",
            "quantity": 1,
            "unit": "kg",
            "item_metadata": {"allergens": [], "allergens_verified": True},
        },
        headers=auth_headers,
    )
    assert res_rice.status_code == 201

    ov = client.get(f"/api/spaces/{sample_space.id}/food/overview", headers=auth_headers).get_json()
    lots_by_name = {l["name"]: l for l in ov["items"]}

    assert lots_by_name["Umerket saus"]["allergen_state"] == "UNKNOWN"
    assert lots_by_name["Umerket saus"]["precision_level"] == "UNCONFIRMED"

    assert lots_by_name["Norvegia"]["allergen_state"] == "DECLARED_UNVERIFIED"
    assert lots_by_name["Norvegia"]["estimated_percent"] == 40

    assert lots_by_name["Basmatiris"]["allergen_state"] == "VERIFIED_NONE"
    assert lots_by_name["Basmatiris"]["precision_level"] == "AVAILABLE_ONLY"

    # Update precision & mark opened
    res_prec = client.post(
        f"/api/spaces/{sample_space.id}/food/items/{mystery_id}/precision",
        json={"precision_level": "ESTIMATED", "estimated_percent": 65},
        headers=auth_headers,
    )
    assert res_prec.status_code == 200
    assert res_prec.get_json()["precision_level"] == "ESTIMATED"

    res_open = client.post(
        f"/api/spaces/{sample_space.id}/food/items/{cheese_id}/open",
        json={"opened": True},
        headers=auth_headers,
    )
    assert res_open.status_code == 200
    assert res_open.get_json()["opened"] is True

    # Register full waste -> status becomes DISPOSED and FOOD_WASTED event emitted
    res_waste = client.post(
        f"/api/spaces/{sample_space.id}/food/items/{cheese_id}/waste",
        json={"waste_all": True, "reason": "SPOILED", "notes": "Mugg"},
        headers=auth_headers,
    )
    assert res_waste.status_code == 200
    w_data = res_waste.get_json()
    assert w_data["status"] == "DISPOSED"
    assert w_data["reason"] == "SPOILED"

    events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id)
    ).scalars().all()
    event_types = {e.event_type for e in events}
    assert {"FOOD_PRECISION_UPDATED", "FOOD_OPENED", "FOOD_WASTED"}.issubset(event_types)


def test_proactive_lifecycle_alerts_idempotent_task_and_generic_task_fefo(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    utility = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Vaskerom", container_type="LOCATION")
    fridge = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="CONTAINER")
    db_session.add_all([utility, fridge])
    db_session.flush()

    soon_service = (date.today() + timedelta(days=5)).isoformat()
    soon_food = (date.today() + timedelta(days=1)).isoformat()

    pump = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=utility.id,
        name="Varmepumpe",
        domain="ASSET",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="IN_USE",
        item_metadata={"next_service_date": soon_service},
    )
    milk_tpl = ItemTemplate(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Melk",
        domain="FOOD",
        default_quantity=Decimal("1.00"),
        default_unit="l",
        default_metadata={"ingredient_key": "melk"},
    )
    db_session.add_all([pump, milk_tpl])
    db_session.flush()

    milk_lot = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=fridge.id,
        name="Melk kartong #1",
        domain="FOOD",
        template_id=milk_tpl.id,
        quantity=Decimal("1.00"),
        unit="l",
        status="AVAILABLE",
        item_metadata={"expiry_date": soon_food, "ingredient_key": "melk"},
    )
    db_session.add(milk_lot)
    db_session.commit()

    # 1. Filtered asset alerts only return Varmepumpe
    res_alerts = client.get(
        f"/api/spaces/{sample_space.id}/lifecycle/alerts?domain=ASSET,CONSUMABLE",
        headers=auth_headers,
    )
    assert res_alerts.status_code == 200
    alerts_data = res_alerts.get_json()
    assert alerts_data["summary"]["total_count"] == 1
    assert alerts_data["alerts"][0]["item_id"] == str(pump.id)
    assert alerts_data["alerts"][0]["alert_type"] == "SERVICE"
    assert alerts_data["alerts"][0]["severity"] == "CRITICAL"

    # 2. Food alert visible under domain=FOOD
    res_food_alerts = client.get(
        f"/api/spaces/{sample_space.id}/lifecycle/alerts?domain=FOOD",
        headers=auth_headers,
    )
    assert res_food_alerts.status_code == 200
    assert res_food_alerts.get_json()["alerts"][0]["item_id"] == str(milk_lot.id)

    # 3. 1-click idempotent task creation from lifecycle alert
    res_t1 = client.post(
        f"/api/spaces/{sample_space.id}/lifecycle/alerts/{pump.id}/create-task",
        json={"alert_type": "SERVICE"},
        headers=auth_headers,
    )
    assert res_t1.status_code == 201
    t1 = res_t1.get_json()
    assert t1["created_new"] is True

    res_t2 = client.post(
        f"/api/spaces/{sample_space.id}/lifecycle/alerts/{pump.id}/create-task",
        json={"alert_type": "SERVICE"},
        headers=auth_headers,
    )
    assert res_t2.status_code == 200
    t2 = res_t2.get_json()
    assert t2["created_new"] is False
    assert t2["task_instance_id"] == t1["task_instance_id"]

    # 4. Generic TaskDefinition template_id resource requirement deducts via FEFO + unit conversion on completion
    res_task_def = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        json={
            "title": "Lag pannekaker",
            "category": "Kjøkken",
            "create_immediate_instance": True,
            "resource_requirements": [
                {
                    "template_id": str(milk_tpl.id),
                    "quantity_needed": 250,
                    "unit": "ml",
                    "is_consumable": True,
                }
            ],
        },
        headers=auth_headers,
    )
    assert res_task_def.status_code == 201
    inst_id = res_task_def.get_json()["immediate_instance"]["id"]

    res_done = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst_id}/complete",
        json={"member_id": str(sample_user.id)},
        headers=auth_headers,
    )
    assert res_done.status_code == 200

    db_session.expire_all()
    milk_after = db_session.execute(select(Item).where(Item.id == milk_lot.id)).scalar_one()
    assert Decimal(str(milk_after.quantity)) == Decimal("0.75")


def test_food_and_lifecycle_space_isolation_and_viewer_rbac(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    other_space = Space(id=uuid.uuid4(), name="Foreign Space")
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    fridge = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="CONTAINER")
    db_session.add_all([other_space, viewer_role, fridge])
    db_session.flush()

    viewer = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-epic4-viewer",
        email="epic4-viewer@example.com",
    )
    milk = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=fridge.id,
        name="Melk",
        domain="FOOD",
        quantity=Decimal("1.00"),
        unit="l",
        status="AVAILABLE",
        item_metadata={"next_service_date": date.today().isoformat()},
    )
    db_session.add(milk)
    db_session.commit()

    viewer_headers = {
        "X-PRP-Proxy-Secret": auth_headers["X-PRP-Proxy-Secret"],
        "Remote-User": viewer.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    # VIEWER can read overview & alerts
    assert client.get(f"/api/spaces/{sample_space.id}/food/overview", headers=viewer_headers).status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/lifecycle/alerts", headers=viewer_headers).status_code == 200

    # VIEWER blocked with 403 on all mutations
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/consume",
            json={"item_id": str(milk.id), "consume_all": True},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/items/{milk.id}/waste",
            json={"waste_all": True, "reason": "EXPIRED"},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/bootstrap-locations",
            json={},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/lifecycle/alerts/{milk.id}/create-task",
            json={},
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # Cross-space isolation rejects item from sample_space when queried under other_space
    owner_other_role = Role(id=uuid.uuid4(), space_id=other_space.id, name="OWNER")
    db_session.add(owner_other_role)
    db_session.flush()
    other_owner = create_test_member(
        db_session,
        space_id=other_space.id,
        role_id=owner_other_role.id,
        subject_id="sub-epic4-other-owner",
        email="other-owner@example.com",
    )
    db_session.commit()

    other_headers = {
        "X-PRP-Proxy-Secret": auth_headers["X-PRP-Proxy-Secret"],
        "Remote-User": other_owner.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    assert (
        client.post(
            f"/api/spaces/{other_space.id}/food/items/{milk.id}/waste",
            json={"waste_all": True, "reason": "EXPIRED"},
            headers=other_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/spaces/{other_space.id}/lifecycle/alerts/{milk.id}/create-task",
            json={},
            headers=other_headers,
        ).status_code
        == 404
    )
