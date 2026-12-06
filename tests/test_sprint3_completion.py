import os
import uuid
from decimal import Decimal
from alembic import command
from alembic.config import Config
from flask.testing import FlaskClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.models import Container, Event, Item, ItemTemplate, Role, Space, SpaceMembership
from tests.helpers import create_test_member


# ---------------------------------------------------------------------------
# WP-1: Alembic Migration 006 (ItemTemplate)
# ---------------------------------------------------------------------------


def test_alembic_upgrade_and_downgrade_item_templates_migration(tmp_path, monkeypatch):
    db_file = tmp_path / "alembic_tpl_verify.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(project_root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(project_root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "006_item_templates")
    eng = create_engine(db_url)
    tables_after_up = set(inspect(eng).get_table_names())
    assert "item_templates" in tables_after_up

    command.downgrade(cfg, "005_procurement_restock")
    tables_after_down = set(inspect(eng).get_table_names())
    assert "item_templates" not in tables_after_down
    assert {"shopping_trips", "procurement_items"}.issubset(tables_after_down)

    command.upgrade(cfg, "head")
    tables_after_reup = set(inspect(eng).get_table_names())
    assert "item_templates" in tables_after_reup
    eng.dispose()


# ---------------------------------------------------------------------------
# WP-1: ItemTemplate CRUD, from_item_id, Seed, Isolation & RBAC (PRP-CAP-021)
# ---------------------------------------------------------------------------


def test_item_template_crud_from_item_seed_and_p1_independence(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    other_space = Space(id=uuid.uuid4(), name="Other Space")
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    shelf = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Hylle A",
        container_type="FURNITURE",
    )
    db_session.add_all([other_space, viewer_role, shelf])
    db_session.flush()

    viewer = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-tpl-viewer",
        email="tpl-viewer@example.com",
    )
    source_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=shelf.id,
        name="ThinkPad X220",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="AVAILABLE",
        tags=["laptop", "lenovo"],
        item_metadata={
            "brand": "Lenovo",
            "model": "X220",
            "serial": "SN-SECRET-001",
            "icon": "laptop",
        },
    )
    db_session.add(source_item)
    db_session.commit()

    # 1. Quick Capture 1-field template creation
    res_quick = client.post(
        f"/api/spaces/{sample_space.id}/item-templates",
        json={"name": "SAMLA 45L"},
        headers=auth_headers,
    )
    assert res_quick.status_code == 201
    t_quick = res_quick.get_json()
    assert t_quick["name"] == "SAMLA 45L"
    assert t_quick["domain"] == "ASSET"
    assert t_quick["default_unit"] == "pcs"

    # 2. Duplicate name returns 409 Conflict
    res_dup = client.post(
        f"/api/spaces/{sample_space.id}/item-templates",
        json={"name": "samla 45l"},
        headers=auth_headers,
    )
    assert res_dup.status_code == 409

    # 3. Create template from existing Item (strips transient serial, keeps brand/model/icon + preferred container)
    res_from_item = client.post(
        f"/api/spaces/{sample_space.id}/item-templates",
        json={"from_item_id": str(source_item.id)},
        headers=auth_headers,
    )
    assert res_from_item.status_code == 201
    t_from = res_from_item.get_json()
    assert t_from["name"] == "ThinkPad X220"
    assert t_from["preferred_container_id"] == str(shelf.id)
    assert t_from["preferred_container_name"] == "Hylle A"
    assert t_from["default_metadata"]["brand"] == "Lenovo"
    assert "serial" not in t_from["default_metadata"]

    # 4. Update template
    res_patch = client.patch(
        f"/api/spaces/{sample_space.id}/item-templates/{t_quick['id']}",
        json={"domain": "CONSUMABLE", "default_quantity": 4, "category": "Oppbevaring"},
        headers=auth_headers,
    )
    assert res_patch.status_code == 200
    assert res_patch.get_json()["domain"] == "CONSUMABLE"
    assert Decimal(str(res_patch.get_json()["default_quantity"])) == Decimal("4.00")

    # 5. Idempotent seed starter templates
    res_seed1 = client.post(
        f"/api/spaces/{sample_space.id}/item-templates/seed",
        json={},
        headers=auth_headers,
    )
    assert res_seed1.status_code == 200
    assert res_seed1.get_json()["created_count"] == 6
    assert res_seed1.get_json()["skipped_count"] == 0

    res_seed2 = client.post(
        f"/api/spaces/{sample_space.id}/item-templates/seed",
        json={},
        headers=auth_headers,
    )
    assert res_seed2.status_code == 200
    assert res_seed2.get_json()["created_count"] == 0
    assert res_seed2.get_json()["skipped_count"] == 6

    # 6. Deleting template leaves source Item completely intact (P1 independence)
    res_del = client.delete(
        f"/api/spaces/{sample_space.id}/item-templates/{t_from['id']}",
        headers=auth_headers,
    )
    assert res_del.status_code == 200
    db_session.expire_all()
    assert db_session.execute(select(Item).where(Item.id == source_item.id)).scalar_one_or_none() is not None

    # 7. RBAC: VIEWER can list templates, cannot mutate
    viewer_headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(viewer.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    assert client.get(f"/api/spaces/{sample_space.id}/item-templates", headers=viewer_headers).status_code == 200
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/item-templates",
            json={"name": "Forbidden"},
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # 8. Cross-space isolation -> 404
    assert client.get(f"/api/spaces/{other_space.id}/item-templates", headers=auth_headers).status_code == 404

    # 9. Append-only events emitted
    ev_types = {
        e.event_type
        for e in db_session.execute(select(Event).where(Event.space_id == sample_space.id)).scalars().all()
    }
    assert {
        "ITEM_TEMPLATE_CREATED",
        "ITEM_TEMPLATE_UPDATED",
        "ITEM_TEMPLATE_DELETED",
        "ITEM_TEMPLATES_SEEDED",
    }.issubset(ev_types)


# ---------------------------------------------------------------------------
# WP-2: Machine-Readable Placement Error Codes (PRP-CAP-013)
# ---------------------------------------------------------------------------


def test_guided_placement_error_codes_backward_compatible(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    c_parent = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Bod",
        container_type="LOCATION",
    )
    db_session.add(c_parent)
    db_session.flush()

    c_child = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        parent_id=c_parent.id,
        name="Hylle",
        container_type="FURNITURE",
    )
    item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=c_child.id,
        name="Hammer",
    )
    db_session.add_all([c_child, item])
    db_session.commit()

    # 1. Self-containment -> ERR_SELF_CONTAINMENT
    res_self = client.patch(
        f"/api/spaces/{sample_space.id}/containers/{c_parent.id}",
        json={"parent_id": str(c_parent.id)},
        headers=auth_headers,
    )
    assert res_self.status_code == 400
    assert "cannot be its own parent" in res_self.get_json()["error"]
    assert res_self.get_json()["error_code"] == "ERR_SELF_CONTAINMENT"

    # 2. Circular containment -> ERR_CIRCULAR_CONTAINMENT
    res_circ = client.patch(
        f"/api/spaces/{sample_space.id}/containers/{c_parent.id}",
        json={"parent_id": str(c_child.id)},
        headers=auth_headers,
    )
    assert res_circ.status_code == 400
    assert "Circular reference" in res_circ.get_json()["error"]
    assert res_circ.get_json()["error_code"] == "ERR_CIRCULAR_CONTAINMENT"

    # 3. Null container on Item move -> ERR_NULL_CONTAINER
    res_null = client.patch(
        f"/api/spaces/{sample_space.id}/items/{item.id}",
        json={"container_id": None},
        headers=auth_headers,
    )
    assert res_null.status_code == 400
    assert res_null.get_json()["error_code"] == "ERR_NULL_CONTAINER"

    # 4. Missing/foreign target container -> ERR_TARGET_NOT_FOUND
    res_missing = client.patch(
        f"/api/spaces/{sample_space.id}/items/{item.id}",
        json={"container_id": str(uuid.uuid4())},
        headers=auth_headers,
    )
    assert res_missing.status_code == 400
    assert res_missing.get_json()["error_code"] == "ERR_TARGET_NOT_FOUND"
