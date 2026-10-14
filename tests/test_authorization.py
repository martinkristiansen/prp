import os
import uuid
from unittest.mock import patch, MagicMock
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app import create_app
from app.models import Space, Role, User, Container, Item, Event
from app.database import bootstrap_database


@pytest.fixture
def viewer_user(db_session: Session, sample_space: Space) -> User:
    """Creates a user with VIEWER role in sample_space."""
    role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    user = User(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        role_id=role.id,
        subject_id="sub-viewer",
        email="viewer@example.com",
    )
    db_session.add_all([role, user])
    db_session.commit()
    return user


@pytest.fixture
def viewer_headers(viewer_user: User) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(viewer_user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


@pytest.fixture
def member_user(db_session: Session, sample_space: Space) -> User:
    """Creates a user with MEMBER role in sample_space."""
    role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
    user = User(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        role_id=role.id,
        subject_id="sub-member",
        email="member@example.com",
    )
    db_session.add_all([role, user])
    db_session.commit()
    return user


@pytest.fixture
def member_headers(member_user: User) -> dict[str, str]:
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


def test_forged_proxy_secret_fails_closed(client: FlaskClient, sample_space: Space, sample_user: User):
    """Request with incorrect proxy secret fails closed with 401."""
    headers = {
        "X-PRP-Proxy-Secret": "malicious-fake-secret",
        "Remote-User": str(sample_user.id),
        "Content-Type": "application/json",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 401
    assert "Invalid or missing proxy verification secret" in res.get_json()["error"]


def test_client_forged_remote_user_without_secret_rejected(client: FlaskClient, sample_space: Space, sample_user: User):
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

def test_stable_subject_mapping_resolves_user(client: FlaskClient, db_session: Session, sample_space: Space, sample_user: User):
    """User is resolved by stable provider subject_id rather than email alone."""
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": sample_user.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 200


def test_subject_takes_precedence_over_unverified_email(client: FlaskClient, db_session: Session, sample_space: Space, sample_user: User):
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

    users = db_session.execute(select(User).where(User.space_id == space.id)).scalars().all()
    assert len(users) >= 1
    assert any(u.subject_id == "dev-owner" for u in users)


def test_repeated_bootstrap_is_idempotent_and_non_destructive(db_session: Session):
    """Repeated bootstrap invocations do not duplicate roles or alter existing users."""
    engine = db_session.get_bind()
    # Run once
    bootstrap_database(engine, is_production=False)
    default_space_id = uuid.UUID(os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111"))

    users_before = db_session.execute(select(User).where(User.space_id == default_space_id)).scalars().all()
    roles_before = db_session.execute(select(Role).where(Role.space_id == default_space_id)).scalars().all()

    # Run second time
    bootstrap_database(engine, is_production=False)

    users_after = db_session.execute(select(User).where(User.space_id == default_space_id)).scalars().all()
    roles_after = db_session.execute(select(Role).where(Role.space_id == default_space_id)).scalars().all()

    assert len(users_after) == len(users_before)
    assert len(roles_after) == len(roles_before)


def test_event_actor_id_matches_authenticated_database_user(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict, sample_user: User):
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

    # Actor must be a real row in users table
    user_row = db_session.execute(select(User).where(User.id == event.actor_id)).scalar_one_or_none()
    assert user_row is not None
    assert user_row.id == sample_user.id
