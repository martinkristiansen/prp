import os
import uuid
import pytest
from sqlalchemy import select, update, delete
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Role, SpaceMembership, Container, Item, Event
from tests.helpers import create_test_member


def test_event_immutability_trigger_blocks_update(db_session: Session, sample_space: Space, sample_user: SpaceMembership):
    """
    Invariant 2: Events are append-only.
    Direct UPDATE queries on the events table MUST trigger an invariant exception.
    """
    event = Event(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        actor_id=sample_user.id,
        event_type="TEST_EVENT",
        payload={"initial": "data"}
    )
    db_session.add(event)
    db_session.commit()

    # Attempt to UPDATE event record directly
    with pytest.raises(Exception, match=r"PRP Invariant Violation: Events are append-only\. UPDATE and DELETE are strictly forbidden\."):
        db_session.execute(
            update(Event).where(Event.id == event.id).values(event_type="MUTATED_EVENT")
        )
        db_session.commit()

    db_session.rollback()


def test_event_immutability_trigger_blocks_delete(db_session: Session, sample_space: Space, sample_user: SpaceMembership):
    """
    Invariant 2: Events are append-only.
    Direct DELETE queries on the events table MUST trigger an invariant exception.
    """
    event = Event(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        actor_id=sample_user.id,
        event_type="TEST_EVENT",
        payload={"data": "preserve_forever"}
    )
    db_session.add(event)
    db_session.commit()

    # Attempt to DELETE event record directly
    with pytest.raises(Exception, match=r"PRP Invariant Violation: Events are append-only\. UPDATE and DELETE are strictly forbidden\."):
        db_session.execute(
            delete(Event).where(Event.id == event.id)
        )
        db_session.commit()

    db_session.rollback()


def test_proxy_authentication_with_uuid(client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership):
    """
    Invariant 4: Identity via verified proxy headers.
    When Remote-User contains a valid UUID with valid proxy secret, that UUID is recognized as actor_id.
    """
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(sample_user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    # Verify identity inspection endpoint
    res = client.get(f"/api/auth/me?space_id={sample_space.id}", headers=headers)
    assert res.status_code == 200
    assert res.get_json()["actor_id"] == str(sample_user.id)

    # Perform an action and verify the event captures this actor_id
    post_res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "Auth Test Container", "container_type": "BOX"}
    )
    assert post_res.status_code == 201
    container_id = post_res.get_json()["id"]

    event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_CREATED"
        )
    ).scalar_one()

    assert event.actor_id == sample_user.id
    assert event.payload["container_id"] == container_id


def test_proxy_authentication_with_email_resolution(client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership):
    """
    When Remote-User header contains a user email with valid proxy secret, it resolves to that user's ID within the space.
    """
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": sample_user.email,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    post_res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "Email Auth Container", "container_type": "SHELF"}
    )
    assert post_res.status_code == 201

    event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_CREATED"
        )
    ).scalar_one()

    assert event.actor_id == sample_user.id


def test_proxy_authentication_fallback_mock(client: FlaskClient, db_session: Session, sample_space: Space):
    """
    In development mode, omitting identity headers safely binds to the Space's bootstrapped development owner.
    In proxy mode without credentials, it strictly fails closed (401).
    """
    # 1. In proxy mode: missing credentials fails closed
    headers = {
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    post_res_proxy = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "Anonymous Container", "container_type": "ROOM"}
    )
    assert post_res_proxy.status_code == 401

    # 2. In explicitly configured development mode:
    # Seed dev owner user in sample_space
    role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="OWNER")
    db_session.add(role)
    db_session.flush()
    dev_user = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=role.id,
        subject_id="dev-owner",
        email="dev@prp.local",
        identity_provider="dev-local",
    )
    db_session.commit()

    orig_mode = os.environ.get("PRP_AUTH_MODE")
    os.environ["PRP_AUTH_MODE"] = "development"
    try:
        post_res_dev = client.post(
            f"/api/spaces/{sample_space.id}/containers",
            headers=headers,
            json={"name": "Dev Mode Container", "container_type": "ROOM"}
        )
        assert post_res_dev.status_code == 201

        event = db_session.execute(
            select(Event).where(
                Event.space_id == sample_space.id,
                Event.event_type == "CONTAINER_CREATED",
                Event.payload["name"].as_string() == "Dev Mode Container"
            )
        ).scalar_one()

        assert event.actor_id == dev_user.id
    finally:
        if orig_mode:
            os.environ["PRP_AUTH_MODE"] = orig_mode
        else:
            os.environ.pop("PRP_AUTH_MODE", None)


def test_space_isolation_containers(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Invariant 1: Space Isolation.
    Data queries and mutations across spaces are strictly prevented.
    Non-member access returns 404 without leaking other spaces.
    """
    # Create secondary space with its own OWNER user
    space_b = Space(id=uuid.uuid4(), name="Secondary Space")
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
        email="user_b@example.com",
    )
    db_session.commit()

    headers_b = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(user_b.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    # Container in Space A (using user A)
    res_a = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Container Space A", "container_type": "LOCATION"}
    )
    assert res_a.status_code == 201
    container_a_id = res_a.get_json()["id"]

    # Container in Space B (using user B)
    res_b = client.post(
        f"/api/spaces/{space_b.id}/containers",
        headers=headers_b,
        json={"name": "Container Space B", "container_type": "LOCATION"}
    )
    assert res_b.status_code == 201
    container_b_id = res_b.get_json()["id"]

    # 1. Listing containers in Space A must NOT include Container B
    list_a = client.get(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers)
    assert list_a.status_code == 200
    ids_in_a = [c["id"] for c in list_a.get_json()]
    assert container_a_id in ids_in_a
    assert container_b_id not in ids_in_a

    # 2. Fetching Container B using Space A URL must return 404
    get_b_via_a = client.get(f"/api/spaces/{sample_space.id}/containers/{container_b_id}", headers=auth_headers)
    assert get_b_via_a.status_code == 404

    # 3. Patching Container B using Space A URL must return 404
    patch_b_via_a = client.patch(
        f"/api/spaces/{sample_space.id}/containers/{container_b_id}",
        headers=auth_headers,
        json={"name": "Illegal Cross-Space Rename"}
    )
    assert patch_b_via_a.status_code == 404

    # 4. User A attempting to directly access Space B route returns 404 (non-member)
    direct_b_via_user_a = client.get(f"/api/spaces/{space_b.id}/containers", headers=auth_headers)
    assert direct_b_via_user_a.status_code == 404

    # 5. Attempting to set parent_id across spaces must return 400
    cross_parent = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Child A with Parent B", "container_type": "BOX", "parent_id": container_b_id}
    )
    assert cross_parent.status_code == 400


def test_space_isolation_items(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Invariant 1: Space Isolation for Items.
    Items cannot be read, placed, or modified across space boundaries.
    """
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
        subject_id="sub-user-b2",
        email="user_b2@example.com",
    )
    db_session.commit()

    headers_b = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(user_b.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    # Create containers in each space
    res_ca = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "CA", "container_type": "BOX"})
    container_a_id = res_ca.get_json()["id"]

    res_cb = client.post(f"/api/spaces/{space_b.id}/containers", headers=headers_b, json={"name": "CB", "container_type": "BOX"})
    container_b_id = res_cb.get_json()["id"]

    # Add item to Container B in Space B (using user B)
    res_item_b = client.post(
        f"/api/spaces/{space_b.id}/containers/{container_b_id}/items",
        headers=headers_b,
        json={"name": "Item B"}
    )
    assert res_item_b.status_code == 201
    item_b_id = res_item_b.get_json()["id"]

    # 1. Attempt to add item to Container B through Space A route -> 404
    cross_add = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_b_id}/items",
        headers=auth_headers,
        json={"name": "Illegal Item"}
    )
    assert cross_add.status_code == 404

    # 2. Attempt to update Item B through Space A route -> 404
    cross_patch = client.patch(
        f"/api/spaces/{sample_space.id}/items/{item_b_id}",
        headers=auth_headers,
        json={"name": "Illegal Item Rename"}
    )
    assert cross_patch.status_code == 404

    # 3. Attempt to move Item B to Container A (cross-space move) -> 400
    cross_move = client.patch(
        f"/api/spaces/{space_b.id}/items/{item_b_id}",
        headers=headers_b,
        json={"container_id": container_a_id}
    )
    assert cross_move.status_code in (400, 404)
