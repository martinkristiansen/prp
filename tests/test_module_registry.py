from __future__ import annotations

import os
import uuid
import pytest
from alembic import command
from alembic.config import Config
from flask.testing import FlaskClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.models import (
    Container,
    Event,
    Item,
    ItemTemplate,
    Recipe,
    Role,
    Space,
    SpaceModule,
    TaskDefinition,
    SpaceMembership,
)
from tests.helpers import create_test_member


def _make_headers(user: SpaceMembership) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": user.subject_id or str(user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


def _set_module_enabled(
    client: FlaskClient,
    space_id: uuid.UUID,
    module_key: str,
    enabled: bool,
    headers: dict[str, str],
) -> None:
    res = client.patch(
        f"/api/spaces/{space_id}/modules/{module_key}",
        headers=headers,
        json={"enabled": enabled},
    )
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["enabled"] is enabled


# ---------------------------------------------------------------------------
# 1. Alembic Migration 010: Upgrade, Backfill, Downgrade, Re-upgrade
# ---------------------------------------------------------------------------


def test_alembic_010_space_modules_upgrade_backfill_and_downgrade(tmp_path, monkeypatch):
    db_file = tmp_path / "alembic_010_verify.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(project_root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(project_root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to 009 first and insert two pre-existing Spaces
    command.upgrade(cfg, "009_media_attachments")
    eng = create_engine(db_url)
    sid1 = str(uuid.uuid4())
    sid2 = str(uuid.uuid4())
    with eng.connect() as conn:
        conn.execute(text("INSERT INTO spaces (id, name) VALUES (:id, :name)"), {"id": sid1, "name": "Space One"})
        conn.execute(text("INSERT INTO spaces (id, name) VALUES (:id, :name)"), {"id": sid2, "name": "Space Two"})
        conn.commit()
    eng.dispose()

    # Upgrade to 010 -> creates space_modules and backfills 5 modules per Space
    command.upgrade(cfg, "010_space_modules")
    eng2 = create_engine(db_url)
    insp = inspect(eng2)
    assert "space_modules" in set(insp.get_table_names())
    cols = {c["name"] for c in insp.get_columns("space_modules")}
    assert {"id", "space_id", "module_key", "enabled", "config_json", "updated_at"}.issubset(cols)

    with eng2.connect() as conn:
        rows = conn.execute(text("SELECT space_id, module_key, enabled FROM space_modules")).all()
    assert len(rows) == 10
    assert all(bool(r[2]) is True for r in rows)
    assert {r[1] for r in rows} == {"inventory", "tasks", "procurement", "food", "integrations"}
    eng2.dispose()

    # Downgrade to 009 -> drops space_modules cleanly
    command.downgrade(cfg, "009_media_attachments")
    eng3 = create_engine(db_url)
    assert "space_modules" not in set(inspect(eng3).get_table_names())
    eng3.dispose()

    # Upgrade back to head -> recreates and backfills cleanly
    command.upgrade(cfg, "head")
    eng4 = create_engine(db_url)
    assert "space_modules" in set(inspect(eng4).get_table_names())
    with eng4.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM space_modules")).scalar_one()
    assert count == 10
    eng4.dispose()


# ---------------------------------------------------------------------------
# 2. Space Modules API: Defaults, RBAC, Validation & Pseudonymous Audit Event
# ---------------------------------------------------------------------------


def test_space_modules_api_defaults_rbac_and_audit_event(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    expected_modules = ["inventory", "tasks", "procurement", "food", "integrations"]

    # GET /api/auth/me exposes enabled_modules
    me_res = client.get(f"/api/auth/me?space_id={sample_space.id}", headers=auth_headers)
    assert me_res.status_code == 200
    assert me_res.get_json()["enabled_modules"] == expected_modules

    # GET /api/spaces/<id>/modules lists all 5 modules enabled by default
    list_res = client.get(f"/api/spaces/{sample_space.id}/modules", headers=auth_headers)
    assert list_res.status_code == 200
    list_data = list_res.get_json()
    assert list_data["space_id"] == str(sample_space.id)
    assert list_data["enabled_modules"] == expected_modules
    assert [m["module_key"] for m in list_data["modules"]] == expected_modules
    assert all(m["enabled"] is True for m in list_data["modules"])

    # GET /api/spaces & POST /api/spaces include enabled_modules and seed DB rows
    spaces_res = client.get(f"/api/spaces?space_id={sample_space.id}", headers=auth_headers)
    assert spaces_res.status_code == 200
    assert spaces_res.get_json()["spaces"][0]["enabled_modules"] == expected_modules

    create_res = client.post(
        f"/api/spaces?space_id={sample_space.id}",
        headers=auth_headers,
        json={"name": "Module Seeded Space"},
    )
    assert create_res.status_code == 201
    created_space = create_res.get_json()
    assert created_space["enabled_modules"] == expected_modules
    seeded_rows = (
        db_session.execute(
            select(SpaceModule).where(SpaceModule.space_id == uuid.UUID(created_space["id"]))
        )
        .scalars()
        .all()
    )
    assert len(seeded_rows) == 5

    # OWNER can disable food with config_json -> 200 + pseudonymous SPACE_MODULE_UPDATED event
    patch_res = client.patch(
        f"/api/spaces/{sample_space.id}/modules/food",
        headers=auth_headers,
        json={"enabled": False, "config_json": {"mode": "minimal"}},
    )
    assert patch_res.status_code == 200
    patched = patch_res.get_json()
    assert patched["module_key"] == "food"
    assert patched["enabled"] is False
    assert patched["config_json"] == {"mode": "minimal"}

    ev = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "SPACE_MODULE_UPDATED",
        )
    ).scalar_one()
    assert ev.actor_id == sample_user.id
    assert ev.payload == {
        "module_key": "food",
        "enabled": False,
        "previous_enabled": True,
    }
    assert "email" not in ev.payload and "subject_id" not in ev.payload

    # MEMBER and VIEWER cannot toggle modules (403)
    for role_name in ("MEMBER", "VIEWER"):
        r = Role(id=uuid.uuid4(), space_id=sample_space.id, name=role_name)
        db_session.add(r)
        db_session.flush()
        u = create_test_member(
            db_session,
            space_id=sample_space.id,
            role_id=r.id,
            subject_id=f"sub-{role_name.lower()}",
            email=f"{role_name.lower()}@example.com",
        )
        db_session.commit()
        res_forbidden = client.patch(
            f"/api/spaces/{sample_space.id}/modules/food",
            headers=_make_headers(u),
            json={"enabled": True},
        )
        assert res_forbidden.status_code == 403

    # Unknown or non-configurable core module keys -> 400
    for bad_key in ("spaces", "auth", "bogus"):
        res_bad = client.patch(
            f"/api/spaces/{sample_space.id}/modules/{bad_key}",
            headers=auth_headers,
            json={"enabled": False},
        )
        assert res_bad.status_code == 400


# ---------------------------------------------------------------------------
# 3. Cross-Space Isolation: Never Leak Disabled Module Status to Outsiders
# ---------------------------------------------------------------------------


def test_cross_space_isolation_never_leaks_disabled_module_status(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    space_b = Space(id=uuid.uuid4(), name="Space B")
    role_b = Role(id=uuid.uuid4(), space_id=space_b.id, name="OWNER")
    db_session.add(space_b)
    db_session.flush()
    db_session.add(role_b)
    db_session.flush()
    user_b = create_test_member(
        db_session,
        space_id=space_b.id,
        role_id=role_b.id,
        subject_id="sub-user-b",
        email="userb@example.com",
    )
    db_session.commit()
    headers_b = _make_headers(user_b)

    # Disable food in sample_space only
    _set_module_enabled(client, sample_space.id, "food", False, auth_headers)

    # 1. Unauthenticated caller -> 401 (not 403 MODULE_DISABLED)
    unauth = client.get(f"/api/spaces/{sample_space.id}/food/overview")
    assert unauth.status_code == 401

    # 2. Member of Space B probing disabled module in sample_space -> 404 Space not found
    cross = client.get(f"/api/spaces/{sample_space.id}/food/overview", headers=headers_b)
    assert cross.status_code == 404

    # 3. Space B still has food enabled -> 200
    own_b = client.get(f"/api/spaces/{space_b.id}/food/overview", headers=headers_b)
    assert own_b.status_code == 200

    # 4. Member of sample_space calling disabled food -> 403 MODULE_DISABLED
    own_a = client.get(f"/api/spaces/{sample_space.id}/food/overview", headers=auth_headers)
    assert own_a.status_code == 403
    body = own_a.get_json()
    assert body["code"] == "MODULE_DISABLED"
    assert body["module_key"] == "food"
    assert body["space_id"] == str(sample_space.id)


# ---------------------------------------------------------------------------
# 4. All 5 Business Modules, Shared Domain Boundaries & Core Platform
# ---------------------------------------------------------------------------


def test_all_five_business_modules_and_shared_domain_boundaries(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    # Seed baseline entities across domains
    container = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Kjøkken / Bod",
        container_type="LOCATION",
    )
    asset_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Alpha Skrutrekker",
        domain="ASSET",
        quantity=1,
        unit="pcs",
        status="AVAILABLE",
        tags=[],
        item_metadata={},
    )
    food_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Alpha Melk",
        domain="FOOD",
        quantity=1,
        unit="L",
        status="AVAILABLE",
        tags=[],
        item_metadata={},
    )
    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Pannekaker",
        base_servings=4,
        prep_minutes=15,
        steps=["Rør sammen"],
        tags=[],
        equipment_notes=[],
        experience_notes=[],
        knowledge_status="DRAFT",
        created_by=sample_user.id,
    )
    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Støvsug",
        estimated_minutes=15,
        difficulty_weight=1,
        base_points=10,
        knowledge_status="DRAFT",
        knowledge_content={"steps": [], "pitfalls": [], "equipment_notes": []},
        default_assignment_mode="BOUNTY_POOL",
    )
    tpl_asset = ItemTemplate(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Batteri AA",
        domain="ASSET",
        default_quantity=4,
        default_unit="pcs",
        default_tags=[],
        default_metadata={},
        created_by=sample_user.id,
    )
    tpl_food = ItemTemplate(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Helmelk",
        domain="FOOD",
        default_quantity=1,
        default_unit="L",
        default_tags=[],
        default_metadata={},
        created_by=sample_user.id,
    )
    db_session.add_all([container, asset_item, food_item, recipe, task_def, tpl_asset, tpl_food])
    db_session.commit()

    # A) Disable FOOD
    _set_module_enabled(client, sample_space.id, "food", False, auth_headers)

    for method, url, payload in (
        ("GET", f"/api/spaces/{sample_space.id}/food/overview", None),
        ("GET", f"/api/spaces/{sample_space.id}/recipes", None),
        ("GET", f"/api/spaces/{sample_space.id}/meal-plan", None),
        ("GET", f"/api/spaces/{sample_space.id}/items/search?domain=FOOD", None),
        ("GET", f"/api/spaces/{sample_space.id}/item-templates?domain=FOOD", None),
        ("GET", f"/api/spaces/{sample_space.id}/lifecycle/alerts?domain=FOOD", None),
        (
            "POST",
            f"/api/spaces/{sample_space.id}/containers/{container.id}/items",
            {"name": "Egg", "domain": "FOOD"},
        ),
    ):
        r = client.open(url, method=method, headers=auth_headers, json=payload)
        assert r.status_code == 403, f"Expected 403 for {method} {url}, got {r.status_code}"
        assert r.get_json()["code"] == "MODULE_DISABLED"
        assert r.get_json()["module_key"] == "food"

    # Inventory & search (non-FOOD) keep working
    search_non_food = client.get(
        f"/api/spaces/{sample_space.id}/items/search?q=Alpha", headers=auth_headers
    )
    assert search_non_food.status_code == 200
    assert [i["name"] for i in search_non_food.get_json()] == ["Alpha Skrutrekker"]

    create_asset = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container.id}/items",
        headers=auth_headers,
        json={"name": "Momentnøkkel", "domain": "ASSET"},
    )
    assert create_asset.status_code == 201

    # B) Re-enable FOOD, disable INVENTORY
    _set_module_enabled(client, sample_space.id, "food", True, auth_headers)
    _set_module_enabled(client, sample_space.id, "inventory", False, auth_headers)

    for method, url, payload in (
        ("POST", f"/api/spaces/{sample_space.id}/containers", {"name": "Ny Boks", "container_type": "BOX"}),
        ("GET", f"/api/spaces/{sample_space.id}/containers/{container.id}", None),
        ("GET", f"/api/spaces/{sample_space.id}/items/search?domain=ASSET", None),
        ("GET", f"/api/spaces/{sample_space.id}/item-templates?domain=ASSET", None),
        ("GET", f"/api/spaces/{sample_space.id}/lifecycle/alerts?domain=ASSET", None),
        (
            "POST",
            f"/api/spaces/{sample_space.id}/containers/{container.id}/items",
            {"name": "Tang", "domain": "ASSET"},
        ),
    ):
        r = client.open(url, method=method, headers=auth_headers, json=payload)
        assert r.status_code == 403, f"Expected 403 for {method} {url}, got {r.status_code}"
        assert r.get_json()["code"] == "MODULE_DISABLED"
        assert r.get_json()["module_key"] == "inventory"

    # Food + container listing (needed by FoodView) keep working, and search returns only FOOD
    assert client.get(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers).status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/food/overview", headers=auth_headers).status_code == 200
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/containers/{container.id}/items",
            headers=auth_headers,
            json={"name": "Havregryn", "domain": "FOOD"},
        ).status_code
        == 201
    )
    search_food_only = client.get(
        f"/api/spaces/{sample_space.id}/items/search?q=Alpha", headers=auth_headers
    )
    assert search_food_only.status_code == 200
    assert [i["name"] for i in search_food_only.get_json()] == ["Alpha Melk"]

    # C) Disable PROCUREMENT (keep food enabled to verify cross-module recipe->procurement guard)
    _set_module_enabled(client, sample_space.id, "procurement", False, auth_headers)
    for method, url, payload in (
        ("GET", f"/api/spaces/{sample_space.id}/procurement", None),
        ("POST", f"/api/spaces/{sample_space.id}/recipes/{recipe.id}/shop-missing", {}),
        ("POST", f"/api/spaces/{sample_space.id}/meal-plan/shop-missing", {}),
    ):
        r = client.open(url, method=method, headers=auth_headers, json=payload)
        assert r.status_code == 403
        assert r.get_json()["code"] == "MODULE_DISABLED"
        assert r.get_json()["module_key"] == "procurement"

    # D) Disable TASKS
    _set_module_enabled(client, sample_space.id, "tasks", False, auth_headers)
    for method, url, payload in (
        ("GET", f"/api/spaces/{sample_space.id}/tasks/definitions", None),
        ("GET", f"/api/tasks/instances?space_id={sample_space.id}", None),
        ("GET", f"/api/spaces/{sample_space.id}/rewards/summary", None),
        ("GET", f"/api/spaces/{sample_space.id}/quests", None),
        ("POST", f"/api/spaces/{sample_space.id}/recipes/{recipe.id}/create-task", {}),
    ):
        r = client.open(url, method=method, headers=auth_headers, json=payload)
        assert r.status_code == 403
        assert r.get_json()["code"] == "MODULE_DISABLED"
        assert r.get_json()["module_key"] == "tasks"

    # E) Disable INTEGRATIONS
    _set_module_enabled(client, sample_space.id, "integrations", False, auth_headers)
    for url in (
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/preview",
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
    ):
        r = client.post(url, headers=auth_headers, json={"ha_url": "http://ha.local", "ha_token": "abc"})
        assert r.status_code == 403
        assert r.get_json()["code"] == "MODULE_DISABLED"
        assert r.get_json()["module_key"] == "integrations"

    # F) Disable remaining FOOD -> ALL 5 business modules disabled, Core Platform remains 200
    _set_module_enabled(client, sample_space.id, "food", False, auth_headers)
    assert client.get(f"/api/auth/me?space_id={sample_space.id}", headers=auth_headers).status_code == 200
    assert client.get(f"/api/spaces?space_id={sample_space.id}", headers=auth_headers).status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/events", headers=auth_headers).status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/media", headers=auth_headers).status_code == 200
    core_search = client.get(f"/api/spaces/{sample_space.id}/items/search?q=Alpha", headers=auth_headers)
    assert core_search.status_code == 200
    assert core_search.get_json() == []
