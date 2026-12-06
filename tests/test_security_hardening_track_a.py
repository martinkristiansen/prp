from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.module_registry import set_space_module_enabled
from app.models import (
    Container,
    Event,
    Item,
    ItemTemplate,
    ProcurementItem,
    RewardLedger,
    Role,
    Space,
    TaskDefinition,
    TaskInstance,
    TaskResourceRequirement,
    SpaceMembership,
)
from app.services.identity_service import get_linked_profile_id_for_membership
from tests.helpers import create_test_member


def _headers_for(user: SpaceMembership) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


# ==============================================================================
# A2: Authorization Ordering, Role Scoping & Task Assignment Hardening
# ==============================================================================

def test_unauthenticated_request_returns_401_for_both_existing_and_unknown_space(
    client: FlaskClient, sample_space: Space
):
    """Unauthenticated callers must receive identical 401 whether a Space UUID exists or not."""
    unknown_space_id = uuid.uuid4()

    res_existing = client.get(f"/api/spaces/{sample_space.id}/containers")
    res_unknown = client.get(f"/api/spaces/{unknown_space_id}/containers")

    assert res_existing.status_code == 401
    assert res_unknown.status_code == 401
    assert res_existing.get_json() == res_unknown.get_json()


def test_authenticated_non_member_returns_404_for_both_existing_and_unknown_space(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    """Authenticated non-members must receive identical 404 for another existing Space and an unknown Space."""
    other_space = Space(id=uuid.uuid4(), name="Other Private Space")
    db_session.add(other_space)
    db_session.commit()

    res_other = client.get(f"/api/spaces/{other_space.id}/containers", headers=auth_headers)
    res_unknown = client.get(f"/api/spaces/{uuid.uuid4()}/containers", headers=auth_headers)

    assert res_other.status_code == 404
    assert res_unknown.status_code == 404
    assert res_other.get_json() == res_unknown.get_json()


def test_cross_space_role_reference_cannot_bypass_space_scoping(
    client: FlaskClient, db_session: Session, sample_space: Space
):
    """DB composite FK fk_space_memberships_space_role prevents assigning a foreign Space's Role to a SpaceMembership."""
    foreign_space = Space(id=uuid.uuid4(), name="Foreign Space")
    foreign_owner_role = Role(id=uuid.uuid4(), space_id=foreign_space.id, name="OWNER")
    db_session.add(foreign_space)
    db_session.flush()
    db_session.add(foreign_owner_role)
    db_session.flush()

    corrupted_mem = SpaceMembership(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        role_id=foreign_owner_role.id,
        status="REVOKED",
    )
    db_session.add(corrupted_mem)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_viewer_mutation_on_disabled_module_returns_capability_403_not_module_disabled(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """Capability check must precede module-disabled check for VIEWER mutations, while VIEWER GET gets MODULE_DISABLED."""
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add(viewer_role)
    db_session.flush()
    viewer = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-viewer-order",
        email="viewer-order@example.com",
    )
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "procurement", False)
    db_session.commit()

    # VIEWER POST mutation -> rejected for missing space:write capability (not MODULE_DISABLED)
    res_post = client.post(
        f"/api/spaces/{sample_space.id}/procurement",
        headers=_headers_for(viewer),
        json={"title": "Milk"},
    )
    assert res_post.status_code == 403
    body_post = res_post.get_json()
    assert body_post.get("code") != "MODULE_DISABLED"
    assert "space:write" in body_post["error"]

    # VIEWER GET read (has space:read) -> rejected with MODULE_DISABLED
    res_get = client.get(
        f"/api/spaces/{sample_space.id}/procurement",
        headers=_headers_for(viewer),
    )
    assert res_get.status_code == 403
    assert res_get.get_json()["code"] == "MODULE_DISABLED"


def test_trigger_task_rejects_cross_space_assignee(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    """Explicit assigned_to on POST /tasks/definitions/<id>/trigger must belong to the current Space."""
    other_space = Space(id=uuid.uuid4(), name="Foreign Space")
    other_role = Role(id=uuid.uuid4(), space_id=other_space.id, name="OWNER")
    db_session.add(other_space)
    db_session.flush()
    db_session.add(other_role)
    db_session.flush()
    other_user = create_test_member(
        db_session,
        space_id=other_space.id,
        role_id=other_role.id,
        subject_id="sub-foreign-assignee",
        email="foreign@example.com",
    )
    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Clean Bench",
        estimated_minutes=15,
        difficulty_weight=1,
        base_points=15,
        default_assignment_mode="BOUNTY_POOL",
    )
    db_session.add(task_def)
    db_session.commit()

    res = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{task_def.id}/trigger",
        headers=auth_headers,
        json={"assigned_to": str(other_user.id)},
    )
    assert res.status_code == 400
    assert "not found in space" in res.get_json()["error"].lower()


def test_round_robin_excludes_viewer_users(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    """ROUND_ROBIN automatic assignment must rotate across OWNER/MEMBER users only, excluding VIEWERs."""
    member_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add_all([member_role, viewer_role])
    db_session.flush()
    member = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=member_role.id,
        subject_id="sub-rr-member",
        email="rr-member@example.com",
    )
    viewer = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-rr-viewer",
        email="rr-viewer@example.com",
    )
    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Take Out Trash",
        estimated_minutes=10,
        difficulty_weight=1,
        base_points=10,
        default_assignment_mode="ROUND_ROBIN",
    )
    db_session.add(task_def)
    db_session.commit()

    assigned_ids = []
    for _ in range(4):
        res = client.post(
            f"/api/spaces/{sample_space.id}/tasks/definitions/{task_def.id}/trigger",
            headers=auth_headers,
            json={},
        )
        assert res.status_code == 201
        assigned_ids.append(res.get_json()["assigned_to"])

    assert str(viewer.id) not in assigned_ids
    assert set(assigned_ids) == {str(sample_user.id), str(member.id)}


# ==============================================================================
# A3: Authenticated Actor vs. Beneficiary Separation (Existing users model)
# ==============================================================================

def test_delegated_task_completion_preserves_caller_as_event_actor_and_credits_beneficiary(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    """
    When authenticated User A completes a task on behalf of User B:
    - All emitted Events (TASK_INSTANCE_COMPLETED, ITEM_UPDATED, PROCUREMENT_SUGGESTED) record actor_id == User A.
    - RewardLedger and TaskInstance.assigned_to credit User B (the beneficiary).
    """
    member_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
    db_session.add(member_role)
    db_session.flush()
    beneficiary = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=member_role.id,
        subject_id="sub-beneficiary",
        email="beneficiary@example.com",
    )
    container = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Laundry", container_type="LOCATION")
    detergent = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Detergent",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="AVAILABLE",
        domain="CONSUMABLE",
    )
    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Run Washing Machine",
        estimated_minutes=15,
        difficulty_weight=1,
        base_points=20,
        default_assignment_mode="BOUNTY_POOL",
    )
    req = TaskResourceRequirement(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=task_def.id,
        resource_id=detergent.id,
        is_consumable=True,
        quantity_needed=Decimal("1.00"),
        unit="pcs",
    )
    inst = TaskInstance(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=task_def.id,
        status="OPEN",
    )
    db_session.add_all([container, detergent, task_def, req, inst])
    db_session.commit()

    # Caller = sample_user (OWNER), beneficiary = beneficiary (MEMBER)
    res = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst.id}/complete",
        headers=auth_headers,
        json={"member_id": str(beneficiary.id)},
    )
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["instance"]["assigned_to"] == str(beneficiary.id)

    # RewardLedger credits beneficiary's MemberProfile
    beneficiary_prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, beneficiary.id)
    ledger = db_session.execute(
        select(RewardLedger).where(RewardLedger.space_id == sample_space.id)
    ).scalars().all()
    assert len(ledger) == 1
    assert ledger[0].member_profile_id == beneficiary_prof_id
    assert ledger[0].points_delta == 20

    # Every emitted event records the authenticated caller (sample_user) as actor_id!
    events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id)
    ).scalars().all()
    event_types = {e.event_type for e in events}
    assert "TASK_INSTANCE_COMPLETED" in event_types
    assert "ITEM_UPDATED" in event_types
    assert "PROCUREMENT_SUGGESTED" in event_types
    for ev in events:
        assert ev.actor_id == sample_user.id, f"Event {ev.event_type} had wrong actor_id={ev.actor_id}"

    completed_ev = next(e for e in events if e.event_type == "TASK_INSTANCE_COMPLETED")
    assert completed_ev.payload["beneficiary_member_id"] == str(beneficiary.id)


# ==============================================================================
# A4: Concurrency Guards & Cross-Module Boundary Hardening
# ==============================================================================

def test_double_task_completion_is_rejected_without_duplicate_rewards(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Sweep Floor",
        estimated_minutes=10,
        difficulty_weight=1,
        base_points=15,
        default_assignment_mode="BOUNTY_POOL",
    )
    inst = TaskInstance(id=uuid.uuid4(), space_id=sample_space.id, task_def_id=task_def.id, status="OPEN")
    db_session.add_all([task_def, inst])
    db_session.commit()

    res1 = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst.id}/complete",
        headers=auth_headers,
        json={},
    )
    assert res1.status_code == 200

    res2 = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst.id}/complete",
        headers=auth_headers,
        json={},
    )
    assert res2.status_code == 400

    ledger = db_session.execute(
        select(RewardLedger).where(RewardLedger.space_id == sample_space.id)
    ).scalars().all()
    assert len(ledger) == 1


def test_disabled_procurement_suppresses_automatic_restock_suggestions(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    container = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Garage", container_type="LOCATION")
    item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Screws",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="AVAILABLE",
        domain="CONSUMABLE",
    )
    db_session.add_all([container, item])
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "procurement", False)
    db_session.commit()

    res = client.patch(
        f"/api/spaces/{sample_space.id}/items/{item.id}",
        headers=auth_headers,
        json={"quantity": 0},
    )
    assert res.status_code == 200

    proc_rows = db_session.execute(
        select(ProcurementItem).where(ProcurementItem.space_id == sample_space.id)
    ).scalars().all()
    assert proc_rows == []


def test_disabled_food_hides_food_items_in_container_detail_and_blocks_food_template_item_creation(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    container = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Pantry", container_type="LOCATION")
    asset_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Blender",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="AVAILABLE",
        domain="ASSET",
    )
    food_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Milk",
        quantity=Decimal("1.00"),
        unit="l",
        status="AVAILABLE",
        domain="FOOD",
    )
    food_tpl = ItemTemplate(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Whole Milk",
        domain="FOOD",
        default_unit="l",
    )
    db_session.add_all([container, asset_item, food_item, food_tpl])
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "food", False)
    db_session.commit()

    # GET /containers/<id> must omit FOOD items when food module is disabled
    res_get = client.get(f"/api/spaces/{sample_space.id}/containers/{container.id}", headers=auth_headers)
    assert res_get.status_code == 200
    item_names = [it["name"] for it in res_get.get_json()["items"]]
    assert "Blender" in item_names
    assert "Milk" not in item_names

    # POST /items with omitted domain + FOOD template_id must be rejected with 403 MODULE_DISABLED (food)
    res_post = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container.id}/items",
        headers=auth_headers,
        json={"name": "New Milk", "template_id": str(food_tpl.id)},
    )
    assert res_post.status_code == 403
    assert res_post.get_json()["code"] == "MODULE_DISABLED"
    assert res_post.get_json()["module_key"] == "food"


def test_ha_import_requires_inventory_module_enabled(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers: dict
):
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "inventory", False)
    db_session.commit()

    res = client.post(
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/preview",
        headers=auth_headers,
        json={"ha_url": "http://ha.local:8123", "ha_token": "dummy"},
    )
    assert res.status_code == 403
    assert res.get_json()["code"] == "MODULE_DISABLED"
    assert res.get_json()["module_key"] == "inventory"


# ==============================================================================
# A5: SQLite Foreign Key Enforcement Check
# ==============================================================================

def test_sqlite_foreign_key_enforcement_blocks_orphan_insert(db_session: Session, sample_space: Space):
    """Inserting a Container with a non-existent space_id must raise IntegrityError under PRAGMA foreign_keys=ON."""
    orphan = Container(
        id=uuid.uuid4(),
        space_id=uuid.uuid4(),  # does not exist in spaces
        name="Orphan Box",
        container_type="CONTAINER",
    )
    db_session.add(orphan)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
