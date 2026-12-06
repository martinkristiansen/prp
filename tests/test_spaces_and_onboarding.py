import os
import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Role, SpaceMembership, Container, Item, TaskDefinition, Recipe, Event
from tests.helpers import create_test_member


def test_spaces_endpoints_require_proxy_secret(client: FlaskClient, sample_user: SpaceMembership):
    """GET and POST /api/spaces fail closed with 401 without valid X-PRP-Proxy-Secret."""
    res_get = client.get("/api/spaces")
    assert res_get.status_code == 401

    res_post = client.post(
        "/api/spaces",
        headers={"Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest"},
        json={"name": "Unauthorized Space"},
    )
    assert res_post.status_code == 401


def test_list_spaces_enforces_strict_membership_isolation(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    """GET /api/spaces returns only Spaces where caller has membership and never leaks other users' Spaces."""
    other_space = Space(id=uuid.uuid4(), name="Secret Neighbor Space")
    other_role = Role(id=uuid.uuid4(), space_id=other_space.id, name="OWNER")
    db_session.add(other_space)
    db_session.flush()
    db_session.add(other_role)
    db_session.flush()
    other_user = create_test_member(
        db_session,
        space_id=other_space.id,
        role_id=other_role.id,
        subject_id="sub-neighbor",
        email="neighbor@example.com",
    )
    db_session.commit()

    res = client.get(f"/api/spaces?space_id={sample_space.id}", headers=auth_headers)
    assert res.status_code == 200
    data = res.get_json()
    space_ids = [s["id"] for s in data["spaces"]]
    assert str(sample_space.id) in space_ids
    assert str(other_space.id) not in space_ids
    assert data["spaces"][0]["name"] == sample_space.name
    assert data["spaces"][0]["role"] == "OWNER"
    assert data["spaces"][0]["is_empty"] is True


def test_create_empty_space_and_start_from_scratch_flow(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    """POST /api/spaces creates a 100% clean empty Space with append-only event and works immediately."""
    res = client.post(
        f"/api/spaces?space_id={sample_space.id}",
        headers=auth_headers,
        json={"name": "Ny leilighet (Fra scratch)"},
    )
    assert res.status_code == 201
    created = res.get_json()
    new_space_id = uuid.UUID(created["id"])

    assert created["name"] == "Ny leilighet (Fra scratch)"
    assert created["role"] == "OWNER"
    assert created["container_count"] == 0
    assert created["item_count"] == 0
    assert created["is_empty"] is True

    # Verify zero demo data seeded in the new Space
    assert db_session.execute(select(Container).where(Container.space_id == new_space_id)).scalars().all() == []
    assert db_session.execute(select(Item).where(Item.space_id == new_space_id)).scalars().all() == []
    assert db_session.execute(select(TaskDefinition).where(TaskDefinition.space_id == new_space_id)).scalars().all() == []
    assert db_session.execute(select(Recipe).where(Recipe.space_id == new_space_id)).scalars().all() == []

    # Verify append-only SPACE_OWNERSHIP_INITIALIZED event emitted
    events = db_session.execute(select(Event).where(Event.space_id == new_space_id)).scalars().all()
    assert len(events) == 1
    assert events[0].event_type == "SPACE_OWNERSHIP_INITIALIZED"
    assert events[0].payload["space_name"] == "Ny leilighet (Fra scratch)"

    # Verify caller can immediately use the new Space via existing auth_headers (UUID or subject)
    me_res = client.get(f"/api/auth/me?space_id={new_space_id}", headers=auth_headers)
    assert me_res.status_code == 200
    assert me_res.get_json()["space_id"] == str(new_space_id)
    assert me_res.get_json()["role"] == "OWNER"

    # Verify caller can create a container and item in the new Space
    c_res = client.post(
        f"/api/spaces/{new_space_id}/containers",
        headers=auth_headers,
        json={"name": "Bod", "container_type": "LOCATION"},
    )
    assert c_res.status_code == 201
    cid = c_res.get_json()["id"]

    i_res = client.post(
        f"/api/spaces/{new_space_id}/containers/{cid}/items",
        headers=auth_headers,
        json={"name": "Skiftenøkkel"},
    )
    assert i_res.status_code == 201

    # Verify list reflects updated counts
    list_res = client.get(f"/api/spaces?space_id={sample_space.id}", headers=auth_headers)
    assert list_res.status_code == 200
    by_id = {s["id"]: s for s in list_res.get_json()["spaces"]}
    assert str(new_space_id) in by_id
    assert by_id[str(new_space_id)]["container_count"] == 1
    assert by_id[str(new_space_id)]["item_count"] == 1
    assert by_id[str(new_space_id)]["is_empty"] is False

    # Verify another user is still blocked with 404 on the newly created Space
    outsider_space = Space(id=uuid.uuid4(), name="Outsider Space")
    outsider_role = Role(id=uuid.uuid4(), space_id=outsider_space.id, name="OWNER")
    db_session.add(outsider_space)
    db_session.flush()
    db_session.add(outsider_role)
    db_session.flush()
    outsider = create_test_member(
        db_session,
        space_id=outsider_space.id,
        role_id=outsider_role.id,
        subject_id="sub-outsider",
        email="outsider@example.com",
    )
    db_session.commit()

    outsider_headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": outsider.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    forbidden_res = client.get(f"/api/spaces/{new_space_id}/containers", headers=outsider_headers)
    assert forbidden_res.status_code == 404


def test_create_space_validation_and_viewer_rbac(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    """Empty or >100 char names fail with 400; VIEWER cannot create Spaces (403)."""
    bad_empty = client.post(
        f"/api/spaces?space_id={sample_space.id}",
        headers=auth_headers,
        json={"name": "   "},
    )
    assert bad_empty.status_code == 400

    bad_long = client.post(
        f"/api/spaces?space_id={sample_space.id}",
        headers=auth_headers,
        json={"name": "A" * 101},
    )
    assert bad_long.status_code == 400

    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add(viewer_role)
    db_session.flush()
    viewer = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-viewer-space",
        email="viewer-space@example.com",
    )
    db_session.commit()

    viewer_headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": viewer.subject_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res_viewer = client.post(
        f"/api/spaces?space_id={sample_space.id}",
        headers=viewer_headers,
        json={"name": "Viewer Attempt"},
    )
    assert res_viewer.status_code == 403


def test_development_mode_spaces_fallback(
    client: FlaskClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
):
    """In development mode without headers, GET/POST /api/spaces resolves dev-owner cleanly."""
    monkeypatch.setenv("PRP_AUTH_MODE", "development")
    monkeypatch.setenv("APP_ENV", "development")

    default_sid = uuid.UUID("11111111-1111-1111-1111-111111111111")
    sp = Space(id=default_sid, name="Default Dev Space")
    owner_role = Role(id=uuid.uuid4(), space_id=default_sid, name="OWNER")
    db_session.add(sp)
    db_session.flush()
    db_session.add(owner_role)
    db_session.flush()
    create_test_member(
        db_session,
        space_id=default_sid,
        role_id=owner_role.id,
        subject_id="dev-owner",
        email="dev@prp.local",
        identity_provider="dev-local",
    )
    db_session.commit()

    res_list = client.get("/api/spaces")
    assert res_list.status_code == 200
    assert any(s["id"] == str(default_sid) for s in res_list.get_json()["spaces"])

    res_create = client.post(
        "/api/spaces",
        headers={"Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest"},
        json={"name": "Demo Sandbox"},
    )
    assert res_create.status_code == 201
    assert res_create.get_json()["is_empty"] is True
