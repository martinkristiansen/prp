import os
import uuid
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
    ProcurementItem,
    Role,
    ShoppingTrip,
    Space,
    TaskDefinition,
    TaskInstance,
    TaskResourceRequirement,
    SpaceMembership,
)
from tests.helpers import create_test_member
from app.schemas import ItemCreate, ItemUpdate
from app.services.inventory_service import (
    create_item as svc_create_item,
    receive_stock_into_item,
    update_item as svc_update_item,
)
from app.services.task_service import complete_task_instance
from app.services.unit_service import convert_quantity, get_unit_family


# ---------------------------------------------------------------------------
# WP-1: Unit Normalization & Decimal Precision
# ---------------------------------------------------------------------------


def test_unit_service_conversions_and_incompatible_fallbacks():
    assert get_unit_family("kg") == "MASS"
    assert get_unit_family("Liter") == "VOLUME"
    assert get_unit_family("stk") == "COUNT"
    assert get_unit_family("pk") is None

    # Mass & volume conversions
    assert convert_quantity(Decimal("1"), "l", "ml") == Decimal("1000.00")
    assert convert_quantity(Decimal("300"), "ml", "liter") == Decimal("0.30")
    assert convert_quantity(Decimal("1.5"), "kg", "g") == Decimal("1500.00")
    assert convert_quantity(Decimal("2"), "stk", "pcs") == Decimal("2.00")

    # Case-insensitive exact match for custom units
    assert convert_quantity(Decimal("3"), "Pk", "pk") == Decimal("3.00")

    # Incompatible families return None (never silently guess)
    assert convert_quantity(Decimal("1"), "kg", "l") is None
    assert convert_quantity(Decimal("1"), "pk", "pcs") is None


def test_inventory_service_decimal_precision_and_unit_receive(
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
):
    fridge = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Fridge",
        container_type="CONTAINER",
    )
    db_session.add(fridge)
    db_session.flush()

    milk = svc_create_item(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        container_id=fridge.id,
        payload=ItemCreate(
            name="Melk",
            quantity=Decimal("0.00"),
            unit="l",
            status="CONSUMED",
        ),
    )
    db_session.commit()

    updated, added, converted = receive_stock_into_item(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        item_id=milk.id,
        added_quantity=Decimal("1500"),
        added_unit="ml",
        purchase_price=Decimal("24.50"),
        currency="NOK",
    )
    db_session.commit()

    assert converted is True
    assert added == Decimal("1.50")
    assert Decimal(str(updated.quantity)) == Decimal("1.50")
    assert updated.status == "AVAILABLE"
    assert updated.item_metadata["last_purchase_price"] == "24.50"
    assert updated.item_metadata["last_purchase_currency"] == "NOK"


# ---------------------------------------------------------------------------
# WP-2: Alembic Migration 005 Upgrade & Downgrade
# ---------------------------------------------------------------------------


def test_alembic_upgrade_and_downgrade_procurement_migration(tmp_path, monkeypatch):
    db_file = tmp_path / "alembic_proc_verify.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(project_root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(project_root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "005_procurement_restock")
    eng = create_engine(db_url)
    tables_after_up = set(inspect(eng).get_table_names())
    assert {"shopping_trips", "procurement_items"}.issubset(tables_after_up)

    command.downgrade(cfg, "004_task_system")
    tables_after_down = set(inspect(eng).get_table_names())
    assert {"shopping_trips", "procurement_items"}.isdisjoint(tables_after_down)
    assert {"task_definitions", "task_instances"}.issubset(tables_after_down)

    command.upgrade(cfg, "head")
    tables_after_reup = set(inspect(eng).get_table_names())
    assert {"shopping_trips", "procurement_items"}.issubset(tables_after_reup)
    eng.dispose()


# ---------------------------------------------------------------------------
# WP-3 & WP-4: API CRUD, Space Isolation, RBAC & Complete Trip
# ---------------------------------------------------------------------------


def test_procurement_crud_space_isolation_and_rbac(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    # Create a second space & a VIEWER in sample_space
    other_space = Space(id=uuid.uuid4(), name="Other Household")
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add_all([other_space, viewer_role])
    db_session.flush()

    viewer = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-viewer",
        email="viewer@example.com",
    )
    db_session.commit()

    # 1. Quick Capture (1-field POST)
    res_create = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        json={"title": "Melk"},
        headers=auth_headers,
    )
    assert res_create.status_code == 201
    created = res_create.get_json()
    assert created["title"] == "Melk"
    assert created["status"] == "PLANNED"
    assert Decimal(str(created["quantity"])) == Decimal("1.00")
    assert created["unit"] == "pcs"

    # 2. Validation error on blank title
    res_bad = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        json={"title": "   "},
        headers=auth_headers,
    )
    assert res_bad.status_code == 422

    # 3. RBAC: VIEWER can read, cannot write
    viewer_headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(viewer.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res_list_viewer = client.get(
        f"/api/spaces/{sample_space.id}/procurement",
        headers=viewer_headers,
    )
    assert res_list_viewer.status_code == 200
    assert len(res_list_viewer.get_json()["items"]) == 1

    res_write_viewer = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        json={"title": "Ost"},
        headers=viewer_headers,
    )
    assert res_write_viewer.status_code == 403

    # 4. Cross-space isolation (returns 404)
    res_cross = client.get(
        f"/api/spaces/{other_space.id}/procurement",
        headers=auth_headers,
    )
    assert res_cross.status_code == 404


def test_task_completion_and_low_stock_restock_suggestions_deduped(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    laundry = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Vaskerom",
        container_type="LOCATION",
    )
    db_session.add(laundry)
    db_session.flush()

    detergent = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=laundry.id,
        name="Color-vaskemiddel",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="AVAILABLE",
        item_metadata={"restock_threshold": 0.5},
    )
    db_session.add(detergent)
    db_session.flush()

    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Vaske klær",
        container_id=laundry.id,
        estimated_minutes=15,
        difficulty_weight=1,
        base_points=15,
    )
    db_session.add(task_def)
    db_session.flush()

    req = TaskResourceRequirement(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=task_def.id,
        resource_id=detergent.id,
        quantity_needed=Decimal("0.60"),
        is_consumable=True,
    )
    instance = TaskInstance(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=task_def.id,
        status="OPEN",
    )
    db_session.add_all([req, instance])
    db_session.commit()

    # Complete task -> detergent drops to 0.40 <= threshold 0.5 -> SUGGESTED restock created
    complete_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=instance.id,
        member_id=sample_user.id,
    )
    db_session.commit()

    suggestions = db_session.execute(
        select(ProcurementItem).where(
            ProcurementItem.space_id == sample_space.id,
            ProcurementItem.linked_item_id == detergent.id,
        )
    ).scalars().all()
    assert len(suggestions) == 1
    assert suggestions[0].status == "SUGGESTED"
    assert suggestions[0].source == "TASK_RESTOCK"
    assert suggestions[0].preferred_container_id == laundry.id

    # Manual decrement to 0.00 -> CONSUMED -> must NOT create a duplicate suggestion!
    svc_update_item(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        item_id=detergent.id,
        patch_data=ItemUpdate(quantity=Decimal("0.00"), status="CONSUMED"),
        trigger_restock=True,
    )
    db_session.commit()

    suggestions_after = db_session.execute(
        select(ProcurementItem).where(
            ProcurementItem.space_id == sample_space.id,
            ProcurementItem.linked_item_id == detergent.id,
        )
    ).scalars().all()
    assert len(suggestions_after) == 1

    # Verify via API summary
    res = client.get(f"/api/spaces/{sample_space.id}/procurement", headers=auth_headers)
    assert res.status_code == 200
    body = res.get_json()
    assert body["summary"]["suggested_count"] == 1


def test_complete_shopping_trip_atomic_receive_and_pending_receive(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    kitchen = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Kjøleskap",
        container_type="CONTAINER",
    )
    db_session.add(kitchen)
    db_session.flush()

    existing_milk = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=kitchen.id,
        name="Tine Lettmelk",
        quantity=Decimal("0.00"),
        unit="l",
        status="CONSUMED",
    )
    db_session.add(existing_milk)
    db_session.commit()

    # Item 1: linked to existing CONSUMED milk (will reactivate & convert 1000 ml -> 1.00 l)
    r1 = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        json={
            "title": "Tine Lettmelk",
            "quantity": 1000,
            "unit": "ml",
            "status": "IN_CART",
            "linked_item_id": str(existing_milk.id),
            "estimated_price": 23,
        },
        headers=auth_headers,
    )
    assert r1.status_code == 201
    p1_id = r1.get_json()["id"]

    # Item 2: new item with preferred_container_id (will create new Item in Kjøleskap)
    r2 = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        json={
            "title": "Gulrøtter",
            "quantity": 500,
            "unit": "g",
            "status": "IN_CART",
            "category": "Grønnsaker",
            "preferred_container_id": str(kitchen.id),
        },
        headers=auth_headers,
    )
    assert r2.status_code == 201
    p2_id = r2.get_json()["id"]

    # Item 3: new item WITHOUT preferred_container_id (must stay PURCHASED, not arbitrarily placed!)
    r3 = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        json={
            "title": "Skruer 4x40",
            "quantity": 1,
            "unit": "pk",
            "status": "IN_CART",
        },
        headers=auth_headers,
    )
    assert r3.status_code == 201
    p3_id = r3.get_json()["id"]

    # Complete trip with 1 click
    res_trip = client.post(
        f"/api/spaces/{sample_space.id}/procurement/complete-trip",
        json={
            "store_name": "REMA 1000",
            "total_actual_price": 149.50,
            "auto_receive": True,
        },
        headers=auth_headers,
    )
    assert res_trip.status_code == 200
    trip_data = res_trip.get_json()
    assert trip_data["purchased_count"] == 3
    assert trip_data["received_count"] == 2
    assert trip_data["pending_receive_count"] == 1
    assert trip_data["trip"]["store_name"] == "REMA 1000"
    assert Decimal(str(trip_data["trip"]["total_actual_price"])) == Decimal("149.50")

    # Verify Item 1 reactivated & converted
    db_session.expire_all()
    milk_after = db_session.execute(select(Item).where(Item.id == existing_milk.id)).scalar_one()
    assert milk_after.status == "AVAILABLE"
    assert Decimal(str(milk_after.quantity)) == Decimal("1.00")

    # Verify Item 2 created in Kjøleskap
    carrots = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id, Item.name == "Gulrøtter")
    ).scalar_one()
    assert carrots.container_id == kitchen.id
    assert Decimal(str(carrots.quantity)) == Decimal("500.00")

    # Verify Item 3 stayed PURCHASED until explicitly placed via /receive
    p3_row = db_session.execute(
        select(ProcurementItem).where(ProcurementItem.id == uuid.UUID(p3_id))
    ).scalar_one()
    assert p3_row.status == "PURCHASED"
    assert p3_row.linked_item_id is None

    res_receive = client.post(
        f"/api/spaces/{sample_space.id}/procurement/{p3_id}/receive",
        json={"container_id": str(kitchen.id)},
        headers=auth_headers,
    )
    assert res_receive.status_code == 200
    assert res_receive.get_json()["status"] == "RECEIVED"
    assert res_receive.get_json()["linked_item_id"] is not None

    # Verify SHOPPING_TRIP_COMPLETED & PROCUREMENT_ITEM_RECEIVED events emitted
    events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id)
    ).scalars().all()
    event_types = {e.event_type for e in events}
    assert "SHOPPING_TRIP_COMPLETED" in event_types
    assert "PROCUREMENT_ITEM_RECEIVED" in event_types

    # Verify trips list endpoint
    res_trips = client.get(
        f"/api/spaces/{sample_space.id}/procurement/trips",
        headers=auth_headers,
    )
    assert res_trips.status_code == 200
    trips = res_trips.get_json()
    assert len(trips) == 1
    assert trips[0]["item_count"] == 3
