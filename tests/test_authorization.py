import os
import uuid
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app import create_app
from app.core.authorization import get_space_entity, require_space_entity, space_scoped_select
from app.models import (
    Container,
    Event,
    Item,
    ItemTemplate,
    MealPlanEntry,
    MediaAttachment,
    ProcurementItem,
    Recipe,
    Role,
    Space,
    TaskDefinition,
    TaskInstance,
    SpaceMembership,
)
from app.database import bootstrap_database
from tests.helpers import create_test_member


@pytest.fixture
def viewer_user(db_session: Session, sample_space: Space) -> SpaceMembership:
    """Creates a user with VIEWER role in sample_space."""
    role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add(role)
    db_session.flush()
    user = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=role.id,
        subject_id="sub-viewer",
        email="viewer@example.com",
    )
    db_session.commit()
    return user


@pytest.fixture
def viewer_headers(viewer_user: SpaceMembership) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(viewer_user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


@pytest.fixture
def member_user(db_session: Session, sample_space: Space) -> SpaceMembership:
    """Creates a user with MEMBER role in sample_space."""
    role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
    db_session.add(role)
    db_session.flush()
    user = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=role.id,
        subject_id="sub-member",
        email="member@example.com",
    )
    db_session.commit()
    return user


@pytest.fixture
def member_headers(member_user: SpaceMembership) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(member_user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


# ==============================================================================
# 1. Trusted Proxy Boundary & Forged Claims Negative Tests
# ==============================================================================

def test_direct_backend_bypass_without_secret_fails_closed(client: FlaskClient, sample_space: Space):
    """Direct request to backend without proxy secret fails closed with 401."""
    res = client.get(f"/api/spaces/{sample_space.id}/containers")
    assert res.status_code == 401
    assert "Invalid or missing proxy verification secret" in res.get_json()["error"]


def test_forged_proxy_secret_fails_closed(client: FlaskClient, sample_space: Space, sample_user: SpaceMembership):
    """Request with incorrect proxy secret fails closed with 401."""
    headers = {
        "X-PRP-Proxy-Secret": "malicious-fake-secret",
        "Remote-User": str(sample_user.id),
        "Content-Type": "application/json",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 401
    assert "Invalid or missing proxy verification secret" in res.get_json()["error"]


def test_client_forged_remote_user_without_secret_rejected(client: FlaskClient, sample_space: Space, sample_user: SpaceMembership):
    """Client sending client-side Remote-User without trusted proxy secret is rejected with 401."""
    headers = {
        "Remote-User": str(sample_user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "Attacker Container", "container_type": "BOX"},
    )
    assert res.status_code == 401
    assert "Invalid or missing proxy verification secret" in res.get_json()["error"]


def test_missing_identity_claims_with_valid_secret_fails_closed(client: FlaskClient, sample_space: Space):
    """Request with valid proxy secret but missing identity claims fails closed with 401."""
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Content-Type": "application/json",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 401
    assert "Missing identity claim from proxy" in res.get_json()["error"]


def test_unknown_identity_claim_fails_closed(client: FlaskClient, sample_space: Space):
    """Request with valid proxy secret but an unknown/unregistered user claim fails closed with 401."""
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(uuid.uuid4()),
        "Content-Type": "application/json",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 401
    assert "User not recognized" in res.get_json()["error"]


# ==============================================================================
# 2. Stable Identity Mapping
# ==============================================================================

def test_stable_subject_mapping_resolves_user(client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership):
    """User is resolved by stable provider subject_id rather than email alone."""
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": sample_user.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 200


def test_subject_takes_precedence_over_unverified_email(client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership):
    """When both Remote-User (subject) and Remote-Email are forwarded, subject takes precedence."""
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": sample_user.subject_id,
        "Remote-Email": "arbitrary-other-email@domain.com",
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res = client.get(f"/api/auth/me?space_id={sample_space.id}", headers=headers)
    assert res.status_code == 200
    assert res.get_json()["actor_id"] == str(sample_user.id)


# ==============================================================================
# 3. Development Mode Isolation
# ==============================================================================

def test_dev_mode_fails_fast_in_production_environment():
    """Configuring PRP_AUTH_MODE=development in production fails fast with RuntimeError."""
    with patch.dict(os.environ, {"APP_ENV": "production", "PRP_AUTH_MODE": "development"}):
        with pytest.raises(RuntimeError, match="FATAL SECURITY REFUSAL: Development authentication mode is strictly forbidden"):
            create_app()


def test_dev_mode_fails_fast_in_staging_environment():
    """Configuring PRP_AUTH_MODE=development in staging fails fast with RuntimeError."""
    with patch.dict(os.environ, {"APP_ENV": "staging", "PRP_AUTH_MODE": "development"}):
        with pytest.raises(RuntimeError, match="FATAL SECURITY REFUSAL: Development authentication mode is strictly forbidden"):
            create_app()


def test_dev_mode_not_enabled_by_default(client: FlaskClient, sample_space: Space):
    """In development environment without explicit PRP_AUTH_MODE=development, proxy mode is enforced."""
    with patch.dict(os.environ, {"APP_ENV": "development", "PRP_AUTH_MODE": ""}):
        res = client.get(f"/api/spaces/{sample_space.id}/containers")
        assert res.status_code == 401


# ==============================================================================
# 4. Unauthorized Space Access (Non-Leaking 404 Errors)
# ==============================================================================

def test_cross_space_read_containers_returns_404_no_leak(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """User in Space A querying Space B containers receives 404 without leaking Space B existence."""
    space_b = Space(id=uuid.uuid4(), name="Space B")
    db_session.add(space_b)
    db_session.commit()

    res = client.get(f"/api/spaces/{space_b.id}/containers", headers=auth_headers)
    assert res.status_code == 404
    assert res.get_json()["error"] == "Space not found"


def test_cross_space_container_detail_returns_404_no_leak(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """User in Space A querying container detail in Space B receives 404."""
    space_b = Space(id=uuid.uuid4(), name="Space B")
    c_b = Container(id=uuid.uuid4(), space_id=space_b.id, name="Secret Box", container_type="BOX")
    db_session.add_all([space_b, c_b])
    db_session.commit()

    res = client.get(f"/api/spaces/{space_b.id}/containers/{c_b.id}", headers=auth_headers)
    assert res.status_code == 404
    assert res.get_json()["error"] == "Space not found"


def test_cross_space_item_search_returns_404_no_leak(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """User in Space A searching items in Space B receives 404."""
    space_b = Space(id=uuid.uuid4(), name="Space B")
    db_session.add(space_b)
    db_session.commit()

    res = client.get(f"/api/spaces/{space_b.id}/items/search?q=test", headers=auth_headers)
    assert res.status_code == 404
    assert res.get_json()["error"] == "Space not found"


def test_cross_space_create_container_returns_404_no_leak(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """User in Space A creating container in Space B receives 404."""
    space_b = Space(id=uuid.uuid4(), name="Space B")
    db_session.add(space_b)
    db_session.commit()

    res = client.post(
        f"/api/spaces/{space_b.id}/containers",
        headers=auth_headers,
        json={"name": "Illegal Box", "container_type": "BOX"},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Space not found"


def test_cross_space_create_item_returns_404_no_leak(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """User in Space A creating item in Space B container receives 404."""
    space_b = Space(id=uuid.uuid4(), name="Space B")
    c_b = Container(id=uuid.uuid4(), space_id=space_b.id, name="Box B", container_type="BOX")
    db_session.add_all([space_b, c_b])
    db_session.commit()

    res = client.post(
        f"/api/spaces/{space_b.id}/containers/{c_b.id}/items",
        headers=auth_headers,
        json={"name": "Illegal Item"},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Space not found"


def test_cross_space_ha_import_returns_404_no_leak(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """User in Space A triggering HA import on Space B receives 404."""
    space_b = Space(id=uuid.uuid4(), name="Space B")
    db_session.add(space_b)
    db_session.commit()

    res = client.post(
        f"/api/spaces/{space_b.id}/integrations/homeassistant/import",
        headers=auth_headers,
        json={"ha_url": "http://ha.local:8123", "ha_token": "secret"},
    )
    assert res.status_code == 404
    assert res.get_json()["error"] == "Space not found"


# ==============================================================================
# 5. Privilege Escalation & Capabilities (403 Forbidden)
# ==============================================================================

def test_viewer_role_can_read_containers_and_search(client: FlaskClient, sample_space: Space, viewer_headers: dict):
    """User with VIEWER role can list containers and search items (200 OK)."""
    res_list = client.get(f"/api/spaces/{sample_space.id}/containers", headers=viewer_headers)
    assert res_list.status_code == 200

    res_search = client.get(f"/api/spaces/{sample_space.id}/items/search", headers=viewer_headers)
    assert res_search.status_code == 200


def test_viewer_role_cannot_create_container_returns_403(client: FlaskClient, sample_space: Space, viewer_headers: dict):
    """User with VIEWER role attempting POST /containers receives 403 Forbidden."""
    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=viewer_headers,
        json={"name": "Forbidden Box", "container_type": "BOX"},
    )
    assert res.status_code == 403
    assert "Forbidden" in res.get_json()["error"]


def test_viewer_role_cannot_update_container_returns_403(client: FlaskClient, db_session: Session, sample_space: Space, viewer_headers: dict):
    """User with VIEWER role attempting PATCH /containers/<id> receives 403 Forbidden."""
    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Existing Box", container_type="BOX")
    db_session.add(c)
    db_session.commit()

    res = client.patch(
        f"/api/spaces/{sample_space.id}/containers/{c.id}",
        headers=viewer_headers,
        json={"name": "Renamed Box"},
    )
    assert res.status_code == 403
    assert "Forbidden" in res.get_json()["error"]


def test_viewer_role_cannot_create_item_returns_403(client: FlaskClient, db_session: Session, sample_space: Space, viewer_headers: dict):
    """User with VIEWER role attempting POST /items receives 403 Forbidden."""
    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Box", container_type="BOX")
    db_session.add(c)
    db_session.commit()

    res = client.post(
        f"/api/spaces/{sample_space.id}/containers/{c.id}/items",
        headers=viewer_headers,
        json={"name": "Forbidden Item"},
    )
    assert res.status_code == 403
    assert "Forbidden" in res.get_json()["error"]


def test_viewer_role_cannot_import_ha_returns_403(client: FlaskClient, sample_space: Space, viewer_headers: dict):
    """User with VIEWER role attempting HA import receives 403 Forbidden."""
    res = client.post(
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
        headers=viewer_headers,
        json={"ha_url": "http://ha.local:8123", "ha_token": "secret"},
    )
    assert res.status_code == 403
    assert "Forbidden" in res.get_json()["error"]


def test_member_role_can_create_and_update_items(client: FlaskClient, db_session: Session, sample_space: Space, member_headers: dict):
    """User with MEMBER role has 'space:write' capability to create containers and items."""
    res_c = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=member_headers,
        json={"name": "Member Box", "container_type": "BOX"},
    )
    assert res_c.status_code == 201
    c_id = res_c.get_json()["id"]

    res_i = client.post(
        f"/api/spaces/{sample_space.id}/containers/{c_id}/items",
        headers=member_headers,
        json={"name": "Member Item"},
    )
    assert res_i.status_code == 201


def test_member_role_cannot_import_ha_returns_403(client: FlaskClient, sample_space: Space, member_headers: dict):
    """User with MEMBER role lacks 'space:import' capability and receives 403 Forbidden."""
    res = client.post(
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
        headers=member_headers,
        json={"ha_url": "http://ha.local:8123", "ha_token": "secret"},
    )
    assert res.status_code == 403
    assert "Forbidden" in res.get_json()["error"]


# ==============================================================================
# 6. CSRF & Origin Protections
# ==============================================================================

def test_state_changing_post_with_untrusted_origin_returns_403(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """State-changing POST with untrusted Origin header is rejected with 403."""
    headers = dict(auth_headers)
    headers["Origin"] = "http://malicious-cross-origin.com"

    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "CSRF Box", "container_type": "BOX"},
    )
    assert res.status_code == 403
    assert "CSRF check failed" in res.get_json()["error"]


def test_state_changing_patch_with_untrusted_referer_returns_403(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """State-changing PATCH with untrusted Referer header is rejected with 403."""
    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Target", container_type="BOX")
    db_session.add(c)
    db_session.commit()

    headers = dict(auth_headers)
    headers["Referer"] = "http://phishing-site.org/exploit"

    res = client.patch(
        f"/api/spaces/{sample_space.id}/containers/{c.id}",
        headers=headers,
        json={"name": "Pwned Target"},
    )
    assert res.status_code == 403
    assert "CSRF check failed" in res.get_json()["error"]


def test_state_changing_post_with_trusted_origin_succeeds(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """State-changing POST with explicitly trusted Origin succeeds."""
    headers = dict(auth_headers)
    headers["Origin"] = "http://localhost:5173"

    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "Trusted Origin Box", "container_type": "BOX"},
    )
    assert res.status_code == 201


# ==============================================================================
# 7. Safe, Idempotent Bootstrap & Event Actor Integrity
# ==============================================================================

def test_bootstrap_database_creates_space_roles_and_user(db_session: Session):
    """Bootstrap creates space, standard roles, and initial owner user."""
    engine = db_session.get_bind()
    bootstrap_database(engine, is_production=False)

    default_space_id = uuid.UUID(os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111"))
    space = db_session.execute(select(Space).where(Space.id == default_space_id)).scalar_one()
    assert space is not None

    roles = db_session.execute(select(Role).where(Role.space_id == space.id)).scalars().all()
    role_names = {r.name for r in roles}
    assert "OWNER" in role_names
    assert "MEMBER" in role_names
    assert "VIEWER" in role_names

    users = db_session.execute(select(SpaceMembership).where(SpaceMembership.space_id == space.id)).scalars().all()
    assert len(users) >= 1
    assert any(u.subject_id == "dev-owner" for u in users)


def test_repeated_bootstrap_is_idempotent_and_non_destructive(db_session: Session):
    """Repeated bootstrap invocations do not duplicate roles or alter existing users."""
    engine = db_session.get_bind()
    # Run once
    bootstrap_database(engine, is_production=False)
    default_space_id = uuid.UUID(os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111"))

    users_before = db_session.execute(select(SpaceMembership).where(SpaceMembership.space_id == default_space_id)).scalars().all()
    roles_before = db_session.execute(select(Role).where(Role.space_id == default_space_id)).scalars().all()

    # Run second time
    bootstrap_database(engine, is_production=False)

    users_after = db_session.execute(select(SpaceMembership).where(SpaceMembership.space_id == default_space_id)).scalars().all()
    roles_after = db_session.execute(select(Role).where(Role.space_id == default_space_id)).scalars().all()

    assert len(users_after) == len(users_before)
    assert len(roles_after) == len(roles_before)


def test_event_actor_id_matches_authenticated_database_user(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict, sample_user: SpaceMembership):
    """Event.actor_id strictly matches the authenticated user and exists in the users table."""
    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Audit Tracked Box", "container_type": "BOX"},
    )
    assert res.status_code == 201

    event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_CREATED",
            Event.payload["name"].as_string() == "Audit Tracked Box"
        )
    ).scalar_one()

    # Actor must match authenticated user
    assert event.actor_id == sample_user.id

    # Actor must be a real row in space_memberships table
    user_row = db_session.execute(
        select(SpaceMembership).where(SpaceMembership.id == event.actor_id)
    ).scalar_one_or_none()
    assert user_row is not None
    assert user_row.id == sample_user.id


# ==============================================================================
# 8. Comprehensive Cross-Space Isolation, Helpers & Alembic Drift Guard
# ==============================================================================

def test_cross_space_isolation_all_api_resources_return_404_no_leak(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict,
):
    """User in Space A receives non-leaking 404 across all Space B resources and cross-Space IDOR attempts."""
    space_b = Space(id=uuid.uuid4(), name="Isolated Space B")
    container_b = Container(
        id=uuid.uuid4(),
        space_id=space_b.id,
        name="Secret Fridge B",
        container_type="FRIDGE",
    )
    tpl_b = ItemTemplate(
        id=uuid.uuid4(),
        space_id=space_b.id,
        name="Secret Milk Template",
        domain="FOOD",
    )
    item_b = Item(
        id=uuid.uuid4(),
        space_id=space_b.id,
        container_id=container_b.id,
        name="Secret Milk",
        domain="FOOD",
        item_metadata={"expiry_date": "2025-01-01"},
    )
    recipe_b = Recipe(
        id=uuid.uuid4(),
        space_id=space_b.id,
        title="Secret Pancakes",
        base_servings=4,
        prep_minutes=15,
    )
    entry_b = MealPlanEntry(
        id=uuid.uuid4(),
        space_id=space_b.id,
        planned_date="2026-12-20",
        meal_slot="DINNER",
        recipe_id=recipe_b.id,
        servings=4,
    )
    proc_b = ProcurementItem(
        id=uuid.uuid4(),
        space_id=space_b.id,
        title="Secret Butter",
        status="PLANNED",
    )
    task_def_b = TaskDefinition(
        id=uuid.uuid4(),
        space_id=space_b.id,
        title="Secret Task B",
    )
    inst_b = TaskInstance(
        id=uuid.uuid4(),
        space_id=space_b.id,
        task_def_id=task_def_b.id,
        status="OPEN",
    )
    media_b = MediaAttachment(
        id=uuid.uuid4(),
        space_id=space_b.id,
        container_id=container_b.id,
        media_kind="IMAGE",
        mime_type="image/webp",
        byte_size=123,
        storage_relpath="secret/b.webp",
        thumb_relpath="secret/b_thumb.webp",
    )
    db_session.add_all(
        [space_b, container_b, tpl_b, item_b, recipe_b, entry_b, proc_b, task_def_b, inst_b, media_b]
    )
    db_session.commit()

    # 1. Space-B URL guard: every resource family rejects Space A actor with 404
    space_b_requests: list[tuple[str, str, dict | None]] = [
        ("GET", f"/api/spaces/{space_b.id}/events", None),
        ("GET", f"/api/spaces/{space_b.id}/media?container_id={container_b.id}", None),
        ("GET", f"/api/spaces/{space_b.id}/media/{media_b.id}/content", None),
        ("GET", f"/api/spaces/{space_b.id}/media/{media_b.id}/thumbnail", None),
        ("PATCH", f"/api/spaces/{space_b.id}/media/{media_b.id}/primary", {}),
        ("DELETE", f"/api/spaces/{space_b.id}/media/{media_b.id}", None),
        ("GET", f"/api/spaces/{space_b.id}/food/overview", None),
        ("POST", f"/api/spaces/{space_b.id}/food/items/{item_b.id}/open", {}),
        ("GET", f"/api/spaces/{space_b.id}/recipes", None),
        ("GET", f"/api/spaces/{space_b.id}/recipes/{recipe_b.id}", None),
        ("GET", f"/api/spaces/{space_b.id}/meal-plan", None),
        ("PATCH", f"/api/spaces/{space_b.id}/meal-plan/{entry_b.id}", {"notes": "x"}),
        ("GET", f"/api/spaces/{space_b.id}/procurement", None),
        ("PATCH", f"/api/spaces/{space_b.id}/procurement/{proc_b.id}", {"title": "Hijack"}),
        ("GET", f"/api/spaces/{space_b.id}/tasks/definitions", None),
        ("GET", f"/api/tasks/definitions?space_id={space_b.id}", None),
        ("GET", f"/api/spaces/{space_b.id}/tasks/instances", None),
        ("GET", f"/api/tasks/instances?space_id={space_b.id}", None),
        ("GET", f"/api/spaces/{space_b.id}/rewards/summary", None),
        ("GET", f"/api/rewards/summary?space_id={space_b.id}", None),
        ("GET", f"/api/spaces/{space_b.id}/quests", None),
        ("GET", f"/api/spaces/{space_b.id}/item-templates", None),
        ("PATCH", f"/api/spaces/{space_b.id}/item-templates/{tpl_b.id}", {"name": "Hijack"}),
        ("GET", f"/api/spaces/{space_b.id}/lifecycle/alerts", None),
        ("GET", f"/api/spaces/{space_b.id}/modules", None),
        ("PATCH", f"/api/spaces/{space_b.id}/modules/food", {"enabled": False}),
        ("GET", f"/api/spaces/{space_b.id}/items/search?q=Secret", None),
    ]
    for method, url, payload in space_b_requests:
        res = client.open(url, method=method, headers=auth_headers, json=payload)
        assert res.status_code == 404, f"Expected 404 for {method} {url}, got {res.status_code}: {res.get_data(as_text=True)}"
        assert res.get_json()["error"] == "Space not found"

    # 2. Cross-Space IDOR guard under Space-A URL with Space-B resource IDs
    cross_space_idor_requests: list[tuple[str, str, dict | None]] = [
        ("GET", f"/api/spaces/{sample_space.id}/containers/{container_b.id}", None),
        ("PATCH", f"/api/spaces/{sample_space.id}/items/{item_b.id}", {"name": "Hijack"}),
        ("GET", f"/api/spaces/{sample_space.id}/media/{media_b.id}/content", None),
        ("DELETE", f"/api/spaces/{sample_space.id}/media/{media_b.id}", None),
        ("POST", f"/api/spaces/{sample_space.id}/food/items/{item_b.id}/open", {}),
        ("GET", f"/api/spaces/{sample_space.id}/recipes/{recipe_b.id}", None),
        ("DELETE", f"/api/spaces/{sample_space.id}/meal-plan/{entry_b.id}", None),
        ("PATCH", f"/api/spaces/{sample_space.id}/procurement/{proc_b.id}", {"title": "Hijack"}),
        ("GET", f"/api/spaces/{sample_space.id}/tasks/definitions/{task_def_b.id}", None),
        ("POST", f"/api/spaces/{sample_space.id}/tasks/instances/{inst_b.id}/skip", {}),
        ("DELETE", f"/api/spaces/{sample_space.id}/item-templates/{tpl_b.id}", None),
        ("POST", f"/api/spaces/{sample_space.id}/lifecycle/alerts/{item_b.id}/create-task", {}),
    ]
    for method, url, payload in cross_space_idor_requests:
        res = client.open(url, method=method, headers=auth_headers, json=payload)
        assert res.status_code == 404, f"Expected 404 for IDOR {method} {url}, got {res.status_code}: {res.get_data(as_text=True)}"

    db_session.expire_all()
    assert db_session.get(Item, item_b.id).name == "Secret Milk"
    assert db_session.get(ProcurementItem, proc_b.id).title == "Secret Butter"
    assert db_session.get(MediaAttachment, media_b.id) is not None
    assert db_session.get(MealPlanEntry, entry_b.id) is not None
    assert db_session.get(ItemTemplate, tpl_b.id) is not None
    assert db_session.get(TaskInstance, inst_b.id).status == "OPEN"


def test_space_scoping_helpers_and_mixin_enforce_space_boundary(
    db_session: Session,
    sample_space: Space,
):
    """Central Space-scoping helpers and SpaceScopedMixin isolate queries to active space_id."""
    space_b = Space(id=uuid.uuid4(), name="Helper Scope Space B")
    c_a = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Box A", container_type="BOX")
    c_b = Container(id=uuid.uuid4(), space_id=space_b.id, name="Box B", container_type="BOX")
    db_session.add_all([space_b, c_a, c_b])
    db_session.commit()

    rows_via_helper = db_session.execute(space_scoped_select(Container, sample_space.id)).scalars().all()
    assert {r.id for r in rows_via_helper} == {c_a.id}

    rows_via_mixin = db_session.execute(Container.for_space(sample_space.id)).scalars().all()
    assert {r.id for r in rows_via_mixin} == {c_a.id}

    assert get_space_entity(db_session, Container, sample_space.id, c_a.id) is not None
    assert get_space_entity(db_session, Container, sample_space.id, c_b.id) is None

    with pytest.raises(LookupError):
        require_space_entity(db_session, Container, sample_space.id, c_b.id)

    with pytest.raises(KeyError):
        require_space_entity(db_session, Container, sample_space.id, c_b.id, error_factory=KeyError)

    with pytest.raises(TypeError):
        space_scoped_select(Space, sample_space.id)


def test_alembic_check_zero_model_drift(tmp_path: Path):
    """Alembic upgrade + alembic check confirms split app/models/ package matches migrations 001-010."""
    project_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(project_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{(tmp_path / 'drift_check.db').as_posix()}")

    command.upgrade(cfg, "head")
    command.check(cfg)
