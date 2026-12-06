from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.module_registry import set_space_module_enabled
from app.models import (
    Container,
    Event,
    Item,
    MemberProfile,
    ProcurementItem,
    RewardLedger,
    Role,
    Space,
    TaskDefinition,
    TaskInstance,
    TaskResourceRequirement,
    SpaceMembership,
)
from app.services.identity_service import create_membership_with_identity, get_linked_profile_id_for_membership


def _headers(subject_or_id: str) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-Subject": subject_or_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


def _make_member(db_session: Session, space: Space, role_name: str, subject: str, email: str, name: str):
    role = db_session.execute(
        select(Role).where(Role.space_id == space.id, Role.name == role_name)
    ).scalar_one_or_none()
    if role is None:
        role = Role(id=uuid.uuid4(), space_id=space.id, name=role_name)
        db_session.add(role)
        db_session.flush()
    acct, mem, prof = create_membership_with_identity(
        db_session,
        space_id=space.id,
        role_id=role.id,
        subject_id=subject,
        email=email,
        display_name=name,
    )
    return mem, acct, mem, prof


def _owner_profile(db_session: Session, space: Space, sample_user: SpaceMembership) -> MemberProfile:
    pid = get_linked_profile_id_for_membership(db_session, space.id, sample_user.id)
    assert pid is not None
    return db_session.get(MemberProfile, pid)  # type: ignore[return-value]


# ==============================================================================
# OD-01: Creation Authority for Passive RESIDENT vs Temporary GUEST
# ==============================================================================


def test_od01_profile_creation_authority_and_guest_expiry(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    _owner_profile(db_session, sample_space, sample_user)
    member_user, _, _, _ = _make_member(
        db_session, sample_space, "MEMBER", "sub-member-od01", "member@example.com", "Partner"
    )
    viewer_user, _, _, _ = _make_member(
        db_session, sample_space, "VIEWER", "sub-viewer-od01", "viewer@example.com", "Viewer"
    )
    db_session.commit()

    # OWNER can create permanent passive RESIDENT
    r_own = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=_headers(sample_user.subject_id),
        json={"display_name": "Emma", "profile_kind": "RESIDENT", "household_role": "Child"},
    )
    assert r_own.status_code == 201
    assert r_own.get_json()["is_linked"] is False
    assert r_own.get_json()["eligible_for_rotation"] is True

    # MEMBER cannot create permanent RESIDENT (403)
    r_mem_res = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=_headers(member_user.subject_id),
        json={"display_name": "Unauthorized Resident", "profile_kind": "RESIDENT"},
    )
    assert r_mem_res.status_code == 403

    # MEMBER creating GUEST without expires_at -> 400
    r_mem_guest_bad = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=_headers(member_user.subject_id),
        json={"display_name": "Grandma", "profile_kind": "GUEST"},
    )
    assert r_mem_guest_bad.status_code == 400

    # MEMBER creating GUEST with future expires_at -> 201 (eligible_for_rotation defaults False)
    future_exp = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    r_mem_guest_ok = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=_headers(member_user.subject_id),
        json={"display_name": "Grandma", "profile_kind": "GUEST", "expires_at": future_exp},
    )
    assert r_mem_guest_ok.status_code == 201
    assert r_mem_guest_ok.get_json()["eligible_for_rotation"] is False

    # VIEWER cannot create any profile (403)
    r_view = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=_headers(viewer_user.subject_id),
        json={"display_name": "Nope", "profile_kind": "GUEST", "expires_at": future_exp},
    )
    assert r_view.status_code == 403


# ==============================================================================
# PPL-024 / OD-16: Synchronous ProfileLifecycleHook (Even When `tasks` Disabled)
# ==============================================================================


def test_profile_lifecycle_hook_clears_open_tasks_even_when_tasks_module_disabled(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    _owner_profile(db_session, sample_space, sample_user)
    emma = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=None,
        display_name="Emma",
        profile_kind="RESIDENT",
        eligible_for_rotation=True,
        status="ACTIVE",
    )
    db_session.add(emma)
    db_session.flush()

    td = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Feed Dog",
        default_assignment_mode="DIRECT",
        default_assignee_profile_id=emma.id,
    )
    db_session.add(td)
    db_session.flush()

    open_inst = TaskInstance(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=td.id,
        assigned_profile_id=emma.id,
        status="OPEN",
    )
    done_inst = TaskInstance(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=td.id,
        assigned_profile_id=emma.id,
        status="DONE",
    )
    db_session.add_all([open_inst, done_inst])

    # Disable `tasks` module BEFORE archiving Emma (OD-16 / OD-22!)
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "tasks", False)
    db_session.commit()

    res_arch = client.post(
        f"/api/spaces/{sample_space.id}/people/{emma.id}/archive",
        headers=_headers(sample_user.subject_id),
    )
    assert res_arch.status_code == 200
    assert res_arch.get_json()["status"] == "ARCHIVED"

    db_session.expire_all()
    td_after = db_session.get(TaskDefinition, td.id)
    open_after = db_session.get(TaskInstance, open_inst.id)
    done_after = db_session.get(TaskInstance, done_inst.id)

    assert td_after.default_assignee_profile_id is None
    assert open_after.assigned_profile_id is None
    # Historical DONE task must remain untouched!
    assert done_after.assigned_profile_id == emma.id

    # Restore works cleanly
    res_rest = client.post(
        f"/api/spaces/{sample_space.id}/people/{emma.id}/restore",
        headers=_headers(sample_user.subject_id),
    )
    assert res_rest.status_code == 200
    assert res_rest.get_json()["status"] == "ACTIVE"


# ==============================================================================
# PPL-030, PPL-031, PPL-032 — Passive Profiles in Tasks, ROUND_ROBIN & Rewards
# + Tightened OD-02 Redemption Matrix + OD-08 Zero Email/Subject in /rewards/summary
# ==============================================================================


def test_passive_profile_task_rotation_completion_and_tightened_od02_redemption(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    owner_prof = _owner_profile(db_session, sample_space, sample_user)
    member_user, _, _, member_prof = _make_member(
        db_session, sample_space, "MEMBER", "sub-partner-od02", "partner@example.com", "Partner"
    )
    emma = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=None,
        display_name="Emma",
        profile_kind="RESIDENT",
        eligible_for_rotation=True,
        status="ACTIVE",
    )
    toddler = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=None,
        display_name="Toddler",
        profile_kind="RESIDENT",
        eligible_for_rotation=False,  # Opted out of ROUND_ROBIN (OD-09)
        status="ACTIVE",
    )
    db_session.add_all([emma, toddler])
    db_session.commit()

    # Create ROUND_ROBIN task definition and trigger 3 instances -> toddler must NEVER be picked
    td_res = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=_headers(sample_user.subject_id),
        json={"title": "Empty Dishwasher", "default_assignment_mode": "ROUND_ROBIN", "base_points": 25},
    )
    assert td_res.status_code == 201
    td_id = td_res.get_json()["id"]

    assigned_pids: list[str] = []
    for _ in range(3):
        tr = client.post(
            f"/api/spaces/{sample_space.id}/tasks/definitions/{td_id}/trigger",
            headers=_headers(sample_user.subject_id),
            json={},
        )
        assert tr.status_code == 201
        assigned_pids.append(tr.get_json()["assigned_profile_id"])
    assert str(toddler.id) not in assigned_pids
    assert str(emma.id) in assigned_pids

    # Trigger direct instance for passive Emma and let Partner (MEMBER) complete it on Emma's behalf
    tr_emma = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{td_id}/trigger",
        headers=_headers(sample_user.subject_id),
        json={"assigned_profile_id": str(emma.id)},
    )
    assert tr_emma.status_code == 201
    assert tr_emma.get_json()["assigned_display_name"] == "Emma"
    inst_id = tr_emma.get_json()["id"]

    comp = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst_id}/complete",
        headers=_headers(member_user.subject_id),
        json={"beneficiary_profile_id": str(emma.id)},
    )
    assert comp.status_code == 200
    assert comp.get_json()["points_earned"] == 25

    # Verify Event.actor_id == Partner, while RewardLedger credits passive Emma (member_id=NULL!)
    ev = db_session.execute(
        select(Event)
        .where(Event.space_id == sample_space.id, Event.event_type == "TASK_INSTANCE_COMPLETED")
        .order_by(Event.timestamp.desc())
    ).scalars().first()
    assert ev is not None
    assert ev.actor_id == member_user.id
    assert ev.payload["beneficiary_profile_id"] == str(emma.id)

    rl = db_session.execute(
        select(RewardLedger).where(RewardLedger.member_profile_id == emma.id)
    ).scalar_one()
    assert rl.points_delta == 25
    assert rl.reason_code == "TASK_COMPLETED"

    # Also award 20 points to Partner (linked MEMBER) so we can test OD-02 redemption matrix
    tr_partner = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{td_id}/trigger",
        headers=_headers(sample_user.subject_id),
        json={"assigned_profile_id": str(member_prof.id)},
    )
    client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{tr_partner.get_json()['id']}/complete",
        headers=_headers(member_user.subject_id),
        json={"beneficiary_profile_id": str(member_prof.id)},
    )

    # OD-08: GET /rewards/summary includes passive Emma & linked members, with ZERO email/subject_id!
    sum_res = client.get(
        f"/api/spaces/{sample_space.id}/rewards/summary",
        headers=_headers(sample_user.subject_id),
    )
    assert sum_res.status_code == 200
    sum_body = sum_res.get_json()
    for m in sum_body["members"]:
        assert "email" not in m
        assert "subject_id" not in m
    emma_bal = next(m for m in sum_body["members"] if m["profile_id"] == str(emma.id))
    assert emma_bal["display_name"] == "Emma"
    assert emma_bal["is_linked"] is False
    assert emma_bal["balance"] == 25

    # Tightened OD-02 redemption matrix:
    # 1. MEMBER redeeming for passive Emma -> 403 Forbidden!
    r_mem_passive = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=_headers(member_user.subject_id),
        json={"member_profile_id": str(emma.id), "points": 10, "reason": "Ice cream"},
    )
    assert r_mem_passive.status_code == 403

    # 2. OWNER redeeming for passive Emma -> 201 Allowed!
    r_own_passive = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=_headers(sample_user.subject_id),
        json={"member_profile_id": str(emma.id), "points": 10, "reason": "Ice cream"},
    )
    assert r_own_passive.status_code == 201
    assert r_own_passive.get_json()["new_balance"] == 15
    assert r_own_passive.get_json()["ledger_entry"]["reason_code"] == "REWARD_REDEEMED"

    # 3. OWNER attempting to redeem for another LINKED MEMBER (Partner) -> 403 Forbidden!
    r_own_linked = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=_headers(sample_user.subject_id),
        json={"member_profile_id": str(member_prof.id), "points": 5, "reason": "Unauthorized spend"},
    )
    assert r_own_linked.status_code == 403

    # 4. MEMBER redeeming for SELF -> 201 Allowed!
    r_mem_self = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=_headers(member_user.subject_id),
        json={"member_profile_id": str(member_prof.id), "points": 5, "reason": "Coffee"},
    )
    assert r_mem_self.status_code == 201
    assert r_mem_self.get_json()["new_balance"] == 20


# ==============================================================================
# PPL-042 — Irreversible Erasure & Self-Service JSON Export
# ==============================================================================


def test_profile_erasure_and_export_privacy_boundaries(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    owner_prof = _owner_profile(db_session, sample_space, sample_user)
    member_user, _, _, member_prof = _make_member(
        db_session, sample_space, "MEMBER", "sub-member-priv", "mpriv@example.com", "Partner"
    )
    emma = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=None,
        display_name="Emma",
        profile_kind="RESIDENT",
        status="ACTIVE",
    )
    db_session.add(emma)
    db_session.commit()

    # MEMBER cannot export OWNER's profile (403)
    r_forbid = client.get(
        f"/api/spaces/{sample_space.id}/people/{owner_prof.id}/export",
        headers=_headers(member_user.subject_id),
    )
    assert r_forbid.status_code == 403

    # MEMBER can export own profile; export excludes other members' PII
    r_self_exp = client.get(
        f"/api/spaces/{sample_space.id}/people/{member_prof.id}/export",
        headers=_headers(member_user.subject_id),
    )
    assert r_self_exp.status_code == 200
    exp_body = r_self_exp.get_json()
    assert exp_body["profile"]["display_name"] == "Partner"
    assert "Emma" not in str(exp_body)
    assert "privacy_notice" in exp_body

    # OWNER irreversibly erases Emma
    r_erase = client.post(
        f"/api/spaces/{sample_space.id}/people/{emma.id}/erase",
        headers=_headers(sample_user.subject_id),
    )
    assert r_erase.status_code == 200
    assert r_erase.get_json()["status"] == "ERASED"
    assert r_erase.get_json()["display_name"] is None

    # MEMBER_PROFILE_ERASED audit event contains zero PII
    ev = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id, Event.event_type == "MEMBER_PROFILE_ERASED")
    ).scalar_one()
    assert ev.payload == {"profile_id": str(emma.id), "previous_status": "ACTIVE"}


# ==============================================================================
# OD-22 — Disabled-Module Cross-Module Automated Write Guards
# ==============================================================================


def test_od22_disabled_inventory_skips_task_deduction_and_procurement_auto_receive(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    _owner_profile(db_session, sample_space, sample_user)
    box = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Garage", container_type="CONTAINER")
    db_session.add(box)
    db_session.flush()
    soap = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=box.id,
        name="Dish Soap",
        domain="CONSUMABLE",
        quantity=Decimal("5.00"),
        unit="pcs",
        status="AVAILABLE",
    )
    db_session.add(soap)
    db_session.flush()

    td = TaskDefinition(id=uuid.uuid4(), space_id=sample_space.id, title="Wash Dishes", base_points=10)
    db_session.add(td)
    db_session.flush()
    req = TaskResourceRequirement(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=td.id,
        resource_id=soap.id,
        quantity_needed=Decimal("2.00"),
        is_consumable=True,
    )
    inst = TaskInstance(id=uuid.uuid4(), space_id=sample_space.id, task_def_id=td.id, status="OPEN")
    proc_item = ProcurementItem(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="AA Batteries",
        domain="CONSUMABLE",
        quantity=Decimal("4.00"),
        unit="pcs",
        status="IN_CART",
        preferred_container_id=box.id,
    )
    db_session.add_all([req, inst, proc_item])

    # Disable `inventory` module
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "inventory", False)
    db_session.commit()

    # 1. Completing task succeeds, but skips deducting Dish Soap because `inventory` is disabled
    r_comp = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst.id}/complete",
        headers=_headers(sample_user.subject_id),
        json={},
    )
    assert r_comp.status_code == 200
    assert r_comp.get_json()["deducted_resources"] == []
    db_session.refresh(soap)
    assert soap.quantity == Decimal("5.00")

    # 2. Completing shopping trip with auto_receive=True leaves item PURCHASED (does not write to disabled inventory)
    r_trip = client.post(
        f"/api/spaces/{sample_space.id}/procurement/complete-trip",
        headers=_headers(sample_user.subject_id),
        json={"item_ids": [str(proc_item.id)], "auto_receive": True, "default_container_id": str(box.id)},
    )
    assert r_trip.status_code in (200, 201)
    db_session.refresh(proc_item)
    assert proc_item.status == "PURCHASED"


def test_reward_ledger_target_check_rejects_both_null(db_session: Session, sample_space: Space):
    bad = RewardLedger(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        member_profile_id=None,  # type: ignore[arg-type]
        points_delta=5,
        reason="Orphan",
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
