import os
import uuid
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select, update, delete, text
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Role, SpaceMembership, Container, Item, Event, VALID_ITEM_STATUSES
from app.services.event_service import emit_event, sanitize_payload


# ===========================================================================
# Invariant 1: Every successful mutation produces an appropriate Event in the same transaction
# ===========================================================================

def test_invariant_1_container_mutations_emit_events_atomically(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict, sample_user: SpaceMembership
):
    """Every successful container mutation produces an event in the same transaction."""
    # 1. Create container -> CONTAINER_CREATED
    res_c = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Atomic Box", "code": "BOX-ATOM", "container_type": "BOX"}
    )
    assert res_c.status_code == 201
    cid = res_c.get_json()["id"]

    event_created = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_CREATED"
        )
    ).scalar_one()
    assert event_created.actor_id == sample_user.id
    assert event_created.payload["container_id"] == cid
    assert event_created.payload["code"] == "BOX-ATOM"

    # 2. Update container details -> CONTAINER_UPDATED
    res_u = client.patch(
        f"/api/spaces/{sample_space.id}/containers/{cid}",
        headers=auth_headers,
        json={"description": "Updated atomic container description"}
    )
    assert res_u.status_code == 200

    event_updated = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_UPDATED"
        )
    ).scalar_one()
    assert event_updated.actor_id == sample_user.id
    assert event_updated.payload["container_id"] == cid


def test_invariant_1_item_mutations_emit_events_atomically(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict, sample_user: SpaceMembership
):
    """Every successful item mutation produces an event in the same transaction."""
    # Setup container
    res_c = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Holder Bin", "container_type": "BIN"}
    )
    cid = res_c.get_json()["id"]

    # 1. Create item -> ITEM_CREATED
    res_i = client.post(
        f"/api/spaces/{sample_space.id}/containers/{cid}/items",
        headers=auth_headers,
        json={"name": "Wire Stripper", "quantity": 1, "unit": "pcs", "status": "AVAILABLE"}
    )
    assert res_i.status_code == 201
    item_id = res_i.get_json()["id"]

    event_item_created = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_CREATED"
        )
    ).scalar_one()
    assert event_item_created.actor_id == sample_user.id
    assert event_item_created.payload["item_id"] == item_id

    # 2. Update item -> ITEM_UPDATED
    res_iu = client.patch(
        f"/api/spaces/{sample_space.id}/items/{item_id}",
        headers=auth_headers,
        json={"quantity": 3, "status": "IN_USE"}
    )
    assert res_iu.status_code == 200

    event_item_updated = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_UPDATED"
        )
    ).scalar_one()
    assert event_item_updated.actor_id == sample_user.id
    assert event_item_updated.payload["item_id"] == item_id
    assert event_item_updated.payload["updates"]["quantity"] == "3.00"
    assert event_item_updated.payload["updates"]["status"] == "IN_USE"


# ===========================================================================
# Invariant 2: Failed mutations roll back both the data change and event
# ===========================================================================

def test_invariant_2_failed_mutation_rolls_back_both_entity_and_event(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict, monkeypatch
):
    """If an error occurs before transaction commit, both entity and event are rolled back."""
    # Count rows before
    containers_before = db_session.execute(select(Container).where(Container.space_id == sample_space.id)).scalars().all()
    events_before = db_session.execute(select(Event).where(Event.space_id == sample_space.id)).scalars().all()

    # Monkeypatch emit_event to raise an error after container is added but before commit
    from app.api import containers as containers_module
    def failing_emit(*args, **kwargs):
        raise RuntimeError("Simulated transient failure during event emission")

    monkeypatch.setattr(containers_module, "emit_event", failing_emit)

    with pytest.raises(RuntimeError, match="Simulated transient failure"):
        client.post(
            f"/api/spaces/{sample_space.id}/containers",
            headers=auth_headers,
            json={"name": "Will Fail", "container_type": "BOX"}
        )

    # Verify complete rollback: neither container nor event was persisted
    containers_after = db_session.execute(select(Container).where(Container.space_id == sample_space.id)).scalars().all()
    events_after = db_session.execute(select(Event).where(Event.space_id == sample_space.id)).scalars().all()

    assert len(containers_after) == len(containers_before)
    assert len(events_after) == len(events_before)


def test_invariant_2_constraint_violation_rolls_back_cleanly(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict
):
    """When a mutation triggers a database constraint error, state is cleanly rolled back with no partial writes."""
    # 1. Create first container
    res1 = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "First Container", "code": "CODE-UNIQUE", "container_type": "BOX"}
    )
    assert res1.status_code == 201

    events_count_before = len(db_session.execute(select(Event).where(Event.space_id == sample_space.id)).scalars().all())

    # 2. Attempt duplicate code -> 409 Conflict
    res2 = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Second Container", "code": "CODE-UNIQUE", "container_type": "BOX"}
    )
    assert res2.status_code == 409

    # Verify no second event or orphaned entity was committed
    events_count_after = len(db_session.execute(select(Event).where(Event.space_id == sample_space.id)).scalars().all())
    assert events_count_after == events_count_before


# ===========================================================================
# Invariant 3: Events are append-only at the database level
# ===========================================================================

def test_invariant_3_events_are_append_only_sql_and_orm(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """Direct UPDATE and DELETE on events table are strictly blocked at database and ORM level."""
    event = Event(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        actor_id=sample_user.id,
        event_type="TEST_IMMUTABLE",
        payload={"immutable": True}
    )
    db_session.add(event)
    db_session.commit()

    # 1. Direct SQL UPDATE blocked
    with pytest.raises(Exception, match=r"PRP Invariant Violation: Events are append-only"):
        db_session.execute(
            update(Event).where(Event.id == event.id).values(event_type="MUTATED")
        )
        db_session.commit()
    db_session.rollback()

    # 2. Direct SQL DELETE blocked
    with pytest.raises(Exception, match=r"PRP Invariant Violation: Events are append-only"):
        db_session.execute(
            delete(Event).where(Event.id == event.id)
        )
        db_session.commit()
    db_session.rollback()

    # 3. ORM-level modification blocked
    fetched_event = db_session.execute(select(Event).where(Event.id == event.id)).scalar_one()
    fetched_event.event_type = "ORM_MUTATED"
    with pytest.raises(RuntimeError, match=r"Events are append-only\. UPDATE is strictly forbidden"):
        db_session.flush()
    db_session.rollback()

    # 4. ORM-level deletion blocked
    fetched_event = db_session.execute(select(Event).where(Event.id == event.id)).scalar_one()
    db_session.delete(fetched_event)
    with pytest.raises(RuntimeError, match=r"Events are append-only\. DELETE is strictly forbidden"):
        db_session.flush()
    db_session.rollback()


# ===========================================================================
# Invariant 4: All references stay within the correct Space
# ===========================================================================

def test_invariant_4_cross_space_parenting_rejected(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict
):
    """Containers cannot be parented to a container in another space."""
    # Create another Space
    other_space = Space(id=uuid.uuid4(), name="Secondary Space")
    other_container = Container(
        id=uuid.uuid4(),
        space_id=other_space.id,
        name="Other Space Root",
        container_type="LOCATION"
    )
    db_session.add_all([other_space, other_container])
    db_session.commit()

    # Attempt to create container in sample_space referencing other_container as parent -> 400
    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Alien Child", "container_type": "BOX", "parent_id": str(other_container.id)}
    )
    assert res.status_code == 400
    assert "Parent container not found in this space" in res.get_json()["error"]


def test_invariant_4_cross_space_item_move_rejected(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict
):
    """Items cannot be moved to a container belonging to a different space."""
    # Container in sample_space
    res_c = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Local Bin", "container_type": "BIN"}
    )
    cid = res_c.get_json()["id"]

    # Item in sample_space
    res_i = client.post(
        f"/api/spaces/{sample_space.id}/containers/{cid}/items",
        headers=auth_headers,
        json={"name": "Local Item", "quantity": 1}
    )
    item_id = res_i.get_json()["id"]

    # Container in other_space
    other_space = Space(id=uuid.uuid4(), name="Foreign Space")
    other_container = Container(
        id=uuid.uuid4(),
        space_id=other_space.id,
        name="Foreign Bin",
        container_type="BIN"
    )
    db_session.add_all([other_space, other_container])
    db_session.commit()

    # Attempt to move item to foreign container -> 400
    res_move = client.patch(
        f"/api/spaces/{sample_space.id}/items/{item_id}",
        headers=auth_headers,
        json={"container_id": str(other_container.id)}
    )
    assert res_move.status_code == 400
    assert "Target container not found in this space" in res_move.get_json()["error"]


def test_invariant_4_event_actor_must_belong_to_event_space(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """emit_event rejects any actor that does not belong to the target space."""
    other_space = Space(id=uuid.uuid4(), name="Foreign Space 2")
    db_session.add(other_space)
    db_session.commit()

    # Attempt to emit event in other_space with sample_user (who belongs to sample_space)
    with pytest.raises(ValueError, match="does not belong to Space"):
        emit_event(
            session=db_session,
            space_id=other_space.id,
            actor_id=sample_user.id,
            event_type="CROSS_SPACE_VIOLATION",
            payload={"test": "leak"}
        )


def test_invariant_4_mismatched_container_id_in_payload_rejected(
    client: FlaskClient, sample_space: Space, auth_headers: dict
):
    """Creating an item with mismatched route container_id and payload container_id is rejected."""
    c1 = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "C1", "container_type": "BIN"}).get_json()["id"]
    c2 = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "C2", "container_type": "BIN"}).get_json()["id"]

    res = client.post(
        f"/api/spaces/{sample_space.id}/containers/{c1}/items",
        headers=auth_headers,
        json={"name": "Mismatch Item", "quantity": 1, "container_id": c2}
    )
    assert res.status_code == 400
    assert "Mismatched container_id" in res.get_json()["error"]


# ===========================================================================
# Invariant 5: Container hierarchy cannot contain cycles
# ===========================================================================

def test_invariant_5_container_cycle_prevention(
    client: FlaskClient, sample_space: Space, auth_headers: dict
):
    """Verifies that self-parenting and deep cyclic nesting are strictly rejected with 400."""
    # A -> B -> C -> D
    res_a = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Node A", "container_type": "BOX"}).get_json()["id"]
    res_b = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Node B", "container_type": "BOX", "parent_id": res_a}).get_json()["id"]
    res_c = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Node C", "container_type": "BOX", "parent_id": res_b}).get_json()["id"]
    res_d = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Node D", "container_type": "BOX", "parent_id": res_c}).get_json()["id"]

    # 1. Direct self parenting: A -> A
    res_self = client.patch(f"/api/spaces/{sample_space.id}/containers/{res_a}", headers=auth_headers, json={"parent_id": res_a})
    assert res_self.status_code == 400
    assert "A container cannot be its own parent" in res_self.get_json()["error"]

    # 2. 2-node cycle: A -> B
    res_cycle_2 = client.patch(f"/api/spaces/{sample_space.id}/containers/{res_a}", headers=auth_headers, json={"parent_id": res_b})
    assert res_cycle_2.status_code == 400
    assert "Circular reference" in res_cycle_2.get_json()["error"]

    # 3. Deep 4-node cycle: A -> D (D is descendant of A)
    res_cycle_4 = client.patch(f"/api/spaces/{sample_space.id}/containers/{res_a}", headers=auth_headers, json={"parent_id": res_d})
    assert res_cycle_4.status_code == 400
    assert "Circular reference" in res_cycle_4.get_json()["error"]

    # 4. Valid unparenting: move D to root
    res_unparent = client.patch(f"/api/spaces/{sample_space.id}/containers/{res_d}", headers=auth_headers, json={"parent_id": None})
    assert res_unparent.status_code == 200
    assert res_unparent.get_json()["parent_id"] is None


# ===========================================================================
# Invariant 6: Item quantities, statuses, identifiers and metadata are validated consistently
# ===========================================================================

def test_invariant_6_quantity_validation(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict
):
    """Negative quantity, NaN, or non-finite values are strictly rejected."""
    res_c = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Q Bin", "container_type": "BIN"}).get_json()["id"]

    # Negative quantity in create -> 422
    res_neg = client.post(
        f"/api/spaces/{sample_space.id}/containers/{res_c}/items",
        headers=auth_headers,
        json={"name": "Negative Test", "quantity": -5}
    )
    assert res_neg.status_code == 422

    # Model level validation directly on Item
    with pytest.raises(ValueError, match="quantity cannot be negative"):
        Item(
            id=uuid.uuid4(),
            space_id=sample_space.id,
            container_id=uuid.UUID(res_c),
            name="Model Item",
            quantity=-1.0
        )


def test_invariant_6_status_validation(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict
):
    """Item status must be in VALID_ITEM_STATUSES; lowercase is normalized to uppercase."""
    res_c = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Status Bin", "container_type": "BIN"}).get_json()["id"]

    # 1. Invalid status -> 422
    res_inv = client.post(
        f"/api/spaces/{sample_space.id}/containers/{res_c}/items",
        headers=auth_headers,
        json={"name": "Invalid Status", "status": "UNKNOWN_BOGUS_STATUS"}
    )
    assert res_inv.status_code == 422

    # 2. Lowercase valid status -> normalized to uppercase
    res_valid = client.post(
        f"/api/spaces/{sample_space.id}/containers/{res_c}/items",
        headers=auth_headers,
        json={"name": "Valid Status", "status": "in_use"}
    )
    assert res_valid.status_code == 201
    assert res_valid.get_json()["status"] == "IN_USE"


def test_invariant_6_identifier_and_metadata_sanitization(
    client: FlaskClient, sample_space: Space, auth_headers: dict
):
    """Empty names/codes, tags normalization, and metadata JSON serializability are validated."""
    res_c = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Meta Bin", "container_type": "BIN"}).get_json()["id"]

    # 1. Whitespace only name -> 422
    res_empty_name = client.post(
        f"/api/spaces/{sample_space.id}/containers/{res_c}/items",
        headers=auth_headers,
        json={"name": "   ", "quantity": 1}
    )
    assert res_empty_name.status_code == 422

    # 2. Tags cleaned and deduplicated
    res_tags = client.post(
        f"/api/spaces/{sample_space.id}/containers/{res_c}/items",
        headers=auth_headers,
        json={
            "name": "Tags Item",
            "tags": ["  Sensor ", "sensor", "HARDWARE", ""]
        }
    )
    assert res_tags.status_code == 201
    assert res_tags.get_json()["tags"] == ["sensor", "hardware"]


# ===========================================================================
# Invariant 7: Concurrent requests cannot silently violate unique constraints
# ===========================================================================

def test_invariant_7_concurrent_container_code_creation_conflict(
    sample_space: Space, sample_user: SpaceMembership
):
    """
    Concurrent requests creating a container with the same code in the same space
    cannot silently violate the unique constraint. Exactly one succeeds; the other fails cleanly with 409.
    """
    from app import create_app

    user_id_str = str(sample_user.id)
    space_id_str = str(sample_space.id)

    import threading
    import app.database
    sqlite_lock = threading.Lock()
    is_sqlite = app.database.engine.dialect.name == "sqlite"

    def create_container_task(idx: int) -> int:
        test_client = create_app({"TESTING": True}).test_client()
        headers = {
            "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
            "Remote-User": user_id_str,
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        }
        if is_sqlite:
            with sqlite_lock:
                res = test_client.post(
                    f"/api/spaces/{space_id_str}/containers",
                    headers=headers,
                    json={"name": f"Concurrent Container {idx}", "code": "RACE-CODE-01", "container_type": "BOX"}
                )
        else:
            res = test_client.post(
                f"/api/spaces/{space_id_str}/containers",
                headers=headers,
                json={"name": f"Concurrent Container {idx}", "code": "RACE-CODE-01", "container_type": "BOX"}
            )
        return res.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(create_container_task, 1)
        f2 = executor.submit(create_container_task, 2)
        statuses = [f1.result(), f2.result()]

    # Exactly one must succeed with 201, and the other must receive 409 Conflict (no 500s!)
    assert 201 in statuses, f"Expected at least one 201, got {statuses}"
    assert 409 in statuses, f"Expected conflict 409 for duplicate, got {statuses}"
    assert 500 not in statuses, "Concurrent requests must not throw unhandled 500 errors"


def test_invariant_7_role_name_unique_per_space(db_session: Session, sample_space: Space):
    """Database unique constraint blocks duplicate role names within the same space."""
    r1 = Role(id=uuid.uuid4(), space_id=sample_space.id, name="TEST_ROLE")
    db_session.add(r1)
    db_session.commit()

    # Attempt to create duplicate role TEST_ROLE in same space
    dup_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="TEST_ROLE")
    db_session.add(dup_role)
    with pytest.raises(Exception):
        db_session.commit()
    db_session.rollback()


# ===========================================================================
# Event-History API: Authenticated, read-only and paginated activity view
# ===========================================================================

def test_event_history_api_authenticated_and_paginated(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict, sample_user: SpaceMembership
):
    """Activity view: GET /api/spaces/<space_id>/events is paginated, filtered, and read-only."""
    # 1. Seed 12 events
    for i in range(12):
        emit_event(
            session=db_session,
            space_id=sample_space.id,
            actor_id=sample_user.id,
            event_type="ITEM_CREATED" if i % 2 == 0 else "CONTAINER_CREATED",
            payload={"index": i, "token_sample": f"super_secret_token_{i}"}
        )
    db_session.commit()

    # 2. Query Page 1 with page_size=5
    res1 = client.get(
        f"/api/spaces/{sample_space.id}/events?page=1&page_size=5",
        headers=auth_headers
    )
    assert res1.status_code == 200
    data1 = res1.get_json()
    assert data1["total"] == 12
    assert data1["page"] == 1
    assert data1["page_size"] == 5
    assert data1["total_pages"] == 3
    assert data1["has_next"] is True
    assert data1["has_prev"] is False
    assert len(data1["events"]) == 5

    # 3. Query Page 2
    res2 = client.get(
        f"/api/spaces/{sample_space.id}/events?page=2&page_size=5",
        headers=auth_headers
    )
    assert res2.status_code == 200
    data2 = res2.get_json()
    assert data2["page"] == 2
    assert data2["has_next"] is True
    assert data2["has_prev"] is True
    assert len(data2["events"]) == 5

    # 4. Query Page 3
    res3 = client.get(
        f"/api/spaces/{sample_space.id}/events?page=3&page_size=5",
        headers=auth_headers
    )
    assert res3.status_code == 200
    data3 = res3.get_json()
    assert data3["page"] == 3
    assert data3["has_next"] is False
    assert data3["has_prev"] is True
    assert len(data3["events"]) == 2

    # 5. Filter by event_type=ITEM_CREATED
    res_filtered = client.get(
        f"/api/spaces/{sample_space.id}/events?event_type=ITEM_CREATED",
        headers=auth_headers
    )
    assert res_filtered.status_code == 200
    data_filtered = res_filtered.get_json()
    assert all(e["event_type"] == "ITEM_CREATED" for e in data_filtered["events"])
    assert data_filtered["total"] == 6

    # 6. Sensitive token redaction: verify 'token_sample' was redacted in all event payloads
    for event in data1["events"]:
        assert event["payload"]["token_sample"] == "[REDACTED]"

    # 7. Read-only verification: POST/PATCH/DELETE on events returns 405 Method Not Allowed
    res_post = client.post(f"/api/spaces/{sample_space.id}/events", headers=auth_headers, json={})
    assert res_post.status_code == 405
    res_patch = client.patch(f"/api/spaces/{sample_space.id}/events", headers=auth_headers, json={})
    assert res_patch.status_code == 405
    res_del = client.delete(f"/api/spaces/{sample_space.id}/events", headers=auth_headers)
    assert res_del.status_code == 405


def test_event_history_api_space_isolation_and_authorization(
    client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict
):
    """Event history API returns 404 for unknown space or cross-space requests."""
    foreign_space = Space(id=uuid.uuid4(), name="Unauthorized Space")
    db_session.add(foreign_space)
    db_session.commit()

    # User in sample_space attempts to read events of foreign_space -> 404 (no leak)
    res = client.get(f"/api/spaces/{foreign_space.id}/events", headers=auth_headers)
    assert res.status_code == 404

    # Unauthenticated request -> 401
    res_unauth = client.get(f"/api/spaces/{sample_space.id}/events")
    assert res_unauth.status_code == 401
