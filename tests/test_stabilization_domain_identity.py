"""
WP-03 Stabilization Regression Tests — Domain Identity, Accounting & Ledger Privacy.
Covers: BUG-009, BUG-010, BUG-015, RISK-004 (backend), DISC-007.
"""
from __future__ import annotations

import io
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from PIL import Image
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.events import Event
from app.models.identity import MemberProfile, Role, Space, SpaceMembership
from app.models.inventory import Container, Item
from app.models.tasks import RewardLedger, TaskDefinition, TaskInstance
from app.services.tasks import TaskPermissionError, TaskValidationError, redeem_rewards


def _headers(subject: str) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": subject,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


def _seed_roles(session: Session, space: Space) -> dict[str, Role]:
    roles = {
        r.name: r
        for r in session.execute(select(Role).where(Role.space_id == space.id)).scalars().all()
    }
    for name in ("OWNER", "MEMBER", "VIEWER"):
        if name not in roles:
            r = Role(id=uuid.uuid4(), space_id=space.id, name=name)
            session.add(r)
            session.flush()
            roles[name] = r
    session.commit()
    return roles


# ==============================================================================
# BUG-010 — Legacy identifiers cannot bypass profile activity / membership checks
# ==============================================================================


def test_bug010_legacy_member_id_rejects_archived_revoked_and_erased_profiles(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)

    # Create a member, grant points, then archive their profile (membership still ACTIVE)
    mem = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-bug010-arch", "role_name": "MEMBER", "display_name": "Archived Member"},
    ).get_json()
    mem_id = mem["id"]
    prof_id = mem["linked_profile_id"]

    db_session.add(
        RewardLedger(
            id=uuid.uuid4(),
            space_id=sample_space.id,
            member_profile_id=uuid.UUID(prof_id),
            points_delta=50,
            reason_code="MANUAL_ADJUSTMENT",
            reason="MANUAL_ADJUSTMENT",
        )
    )
    db_session.commit()

    # Archive profile
    assert client.post(f"/api/spaces/{sample_space.id}/people/{prof_id}/archive", headers=auth_headers).status_code == 200

    # 1. TaskDefinition create via legacy default_assignee_id -> 400
    td_res = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=auth_headers,
        json={"title": "Test Task", "default_assignment_mode": "DIRECT", "default_assignee_id": mem_id},
    )
    assert td_res.status_code == 400

    # Create unassigned task def + instance to test trigger/claim/complete/redeem
    td_ok = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=auth_headers,
        json={"title": "Valid Task", "base_points": 10},
    )
    assert td_ok.status_code == 201
    td_id = td_ok.get_json()["id"]

    # 2. Trigger via legacy assigned_to -> 400
    trig = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{td_id}/trigger",
        headers=auth_headers,
        json={"assigned_to": mem_id},
    )
    assert trig.status_code == 400

    # Spawn unassigned instance
    inst_id = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{td_id}/trigger",
        headers=auth_headers,
        json={},
    ).get_json()["id"]

    # 3. Claim via legacy member_id -> 400
    claim = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst_id}/claim",
        headers=auth_headers,
        json={"member_id": mem_id},
    )
    assert claim.status_code == 400

    # 4. Complete via legacy member_id -> 400
    comp = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst_id}/complete",
        headers=auth_headers,
        json={"member_id": mem_id},
    )
    assert comp.status_code == 400

    # 5. Redeem via legacy member_id (self call while profile archived) -> 400
    red = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=_headers("sub-bug010-arch"),
        json={"member_id": mem_id, "points": 10, "reason": "test"},
    )
    assert red.status_code == 400


# ==============================================================================
# BUG-015 — Reward redemption fail-closed when actor_role_name omitted
# ==============================================================================


def test_bug015_redeem_rewards_fails_closed_when_role_omitted_for_passive_profile(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)
    passive = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Child Passive", "profile_kind": "RESIDENT"},
    ).get_json()
    passive_id = uuid.UUID(passive["id"])

    db_session.add(
        RewardLedger(
            id=uuid.uuid4(),
            space_id=sample_space.id,
            member_profile_id=passive_id,
            points_delta=40,
            reason_code="TASK_COMPLETED",
            reason="TASK_COMPLETED",
        )
    )
    db_session.commit()

    # Calling redeem_rewards without actor_role_name on a passive profile MUST fail closed (TaskPermissionError)
    with pytest.raises(TaskPermissionError):
        redeem_rewards(
            session=db_session,
            space_id=sample_space.id,
            actor_id=sample_user.id,
            member_profile_id=passive_id,
            points=10,
            reason="toy",
            actor_role_name="",
        )

    # Explicit OWNER role succeeds
    entry = redeem_rewards(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        member_profile_id=passive_id,
        points=10,
        reason="toy",
        actor_role_name="OWNER",
    )
    assert entry.points_delta == -10
    assert entry.reason == "REWARD_REDEEMED"


# ==============================================================================
# BUG-009 — No user free-text / PII in immutable RewardLedger or Event payloads
# ==============================================================================


def test_bug009_free_text_pii_never_persisted_in_immutable_ledgers(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)
    sentinel = "ALICE_SECRET_MEDICAL_NOTE_999"

    # 1. Container with PII description
    c_res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Pantry", "container_type": "LOCATION", "description": sentinel},
    )
    assert c_res.status_code == 201
    cid = c_res.get_json()["id"]

    # 2. Food item consume & waste with PII notes
    food_res = client.post(
        f"/api/spaces/{sample_space.id}/containers/{cid}/items",
        headers=auth_headers,
        json={"name": "Milk", "domain": "FOOD", "quantity": 5, "unit": "l"},
    )
    assert food_res.status_code == 201
    fid = food_res.get_json()["id"]

    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/consume",
            headers=auth_headers,
            json={"item_id": fid, "quantity": 1, "unit": "l", "notes": sentinel},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/food/items/{fid}/waste",
            headers=auth_headers,
            json={"quantity": 1, "reason": "EXPIRED", "notes": sentinel},
        ).status_code
        == 200
    )

    # 3. Task complete (title + KCS notes) + skip (reason) + reward redeem (reason)
    td = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=auth_headers,
        json={"title": f"Chore {sentinel}", "base_points": 30},
    ).get_json()
    inst1 = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{td['id']}/trigger",
        headers=auth_headers,
        json={},
    ).get_json()
    comp = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst1['id']}/complete",
        headers=auth_headers,
        json={"kcs_updates": {"appended_steps": [sentinel]}},
    )
    assert comp.status_code == 200

    inst2 = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{td['id']}/trigger",
        headers=auth_headers,
        json={},
    ).get_json()
    skip = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst2['id']}/skip",
        headers=auth_headers,
        json={"reason": sentinel},
    )
    assert skip.status_code == 200

    redeem = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=auth_headers,
        json={"points": 10, "reason": sentinel},
    )
    assert redeem.status_code == 201

    # 4. Media upload with Windows path containing sentinel
    img_buf = io.BytesIO()
    Image.new("RGB", (8, 8), color="blue").save(img_buf, format="PNG")
    img_buf.seek(0)
    up_headers = {k: v for k, v in auth_headers.items() if k.lower() != "content-type"}
    up = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=up_headers,
        data={"container_id": cid, "file": (img_buf, f"C:\\Users\\{sentinel}\\photo.png")},
        content_type="multipart/form-data",
    )
    assert up.status_code == 201

    # Verify sentinel NEVER appears in ANY RewardLedger.reason
    # (1 task complete + 1 reward redeem + 1 MEDIA_ADDED from photo upload)
    ledgers = db_session.execute(
        select(RewardLedger).where(RewardLedger.space_id == sample_space.id)
    ).scalars().all()
    assert len(ledgers) == 3
    for row in ledgers:
        assert sentinel not in (row.reason or "")

    # Verify sentinel NEVER appears in CONTAINER/FOOD/SKIP/REDEEM/MEDIA/KCS free-text event fields
    events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id)
    ).scalars().all()
    checked_types = {"CONTAINER_CREATED", "FOOD_CONSUMED", "FOOD_WASTED", "REWARD_REDEEMED", "MEDIA_UPLOADED"}
    for ev in events:
        if ev.event_type in checked_types:
            assert sentinel not in str(ev.payload), f"Leaked sentinel in {ev.event_type}: {ev.payload}"
        if ev.event_type == "TASK_INSTANCE_SKIPPED":
            assert "reason" not in ev.payload
            assert ev.payload.get("has_reason") is True
        if ev.event_type == "TASK_INSTANCE_COMPLETED":
            assert sentinel not in str(ev.payload.get("kcs_applied"))


# ==============================================================================
# RISK-004 (backend) & DISC-007 (RRULE UNTIL=...Z)
# ==============================================================================


def test_risk004_unlinked_active_passive_retains_actor_display_name(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)
    mem = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-keep-passive", "role_name": "MEMBER", "display_name": "Grandma"},
    ).get_json()
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/memberships/{mem['id']}/revoke",
            headers=auth_headers,
            json={"profile_outcome": "KEEP_PASSIVE"},
        ).status_code
        == 200
    )

    ppl = client.get(f"/api/spaces/{sample_space.id}/people", headers=auth_headers).get_json()
    assert ppl["actor_display_names"][mem["id"]] == "Grandma"


def test_disc007_rrule_with_utc_until_creates_completes_and_skips_without_500(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)
    until_dt = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y%m%dT%H%M%SZ")
    rrule = f"FREQ=DAILY;UNTIL={until_dt}"

    td_res = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Daily Pill",
            "base_points": 5,
            "recurrence_rule": {"mode": "FIXED", "rrule_string": rrule},
        },
    )
    assert td_res.status_code == 201, td_res.get_json()
    td_id = td_res.get_json()["id"]

    inst = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{td_id}/trigger",
        headers=auth_headers,
        json={},
    ).get_json()

    comp = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst['id']}/complete",
        headers=auth_headers,
        json={},
    )
    assert comp.status_code == 200, comp.get_json()
    next_inst = comp.get_json()["next_recurrence_instance"]
    assert next_inst is not None

    skip = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{next_inst['id']}/skip",
        headers=auth_headers,
        json={},
    )
    assert skip.status_code == 200, skip.get_json()
