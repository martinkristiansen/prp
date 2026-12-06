from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError

from app.models import (
    Event,
    MemberProfile,
    RewardLedger,
    Role,
    Space,
    SpaceMembership,
    TaskDefinition,
    TaskInstance,
    UserAccount,
)
from app.services.identity_service import get_linked_profile_id_for_membership


def _headers_for(subject_or_id: str) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": subject_or_id,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


def _seed_roles_and_owner(db_session, sample_space: Space, sample_user: SpaceMembership):
    for name in ("MEMBER", "VIEWER"):
        existing = db_session.execute(
            select(Role).where(Role.space_id == sample_space.id, Role.name == name)
        ).scalar_one_or_none()
        if existing is None:
            db_session.add(Role(id=uuid.uuid4(), space_id=sample_space.id, name=name))
    db_session.commit()
    prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    prof = db_session.get(MemberProfile, prof_id) if prof_id else None
    return sample_user.user_account, sample_user, prof


def test_membership_rbac_grant_role_change_and_last_owner_guard(
    client, db_session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _, owner_mem, _ = _seed_roles_and_owner(db_session, sample_space, sample_user)

    # OWNER lists memberships and sees subject_id/email (OD-08: OWNER-only)
    resp = client.get(f"/api/spaces/{sample_space.id}/memberships", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.get_json()
    assert len(body["memberships"]) == 1
    assert body["memberships"][0]["subject_id"] == "sub-testuser"
    assert body["memberships"][0]["role_name"] == "OWNER"

    # Cannot demote or revoke the sole active OWNER (PPL-044)
    demote_sole = client.patch(
        f"/api/spaces/{sample_space.id}/memberships/{owner_mem.id}",
        headers=auth_headers,
        json={"role_name": "MEMBER"},
    )
    assert demote_sole.status_code == 409

    revoke_sole = client.post(
        f"/api/spaces/{sample_space.id}/memberships/{owner_mem.id}/revoke",
        headers=auth_headers,
        json={"profile_outcome": "ARCHIVED"},
    )
    assert revoke_sole.status_code == 409

    # OWNER grants MEMBER access to a new verified subject
    grant_resp = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={
            "subject_id": "sub-alex-inc3",
            "email": "alex@example.org",
            "role_name": "MEMBER",
            "display_name": "Alex",
        },
    )
    assert grant_resp.status_code == 201
    alex_mem = grant_resp.get_json()
    assert alex_mem["role_name"] == "MEMBER"
    assert alex_mem["linked_profile_display_name"] == "Alex"
    assert alex_mem["original_profile_id"] == alex_mem["linked_profile_id"]

    # Non-OWNER (MEMBER) is forbidden from /memberships (403)
    alex_headers = _headers_for("sub-alex-inc3")
    forbidden_list = client.get(f"/api/spaces/{sample_space.id}/memberships", headers=alex_headers)
    assert forbidden_list.status_code == 403

    # /people directory NEVER exposes email or subject_id (OD-08)
    people_resp = client.get(f"/api/spaces/{sample_space.id}/people", headers=alex_headers)
    assert people_resp.status_code == 200
    for p in people_resp.get_json()["people"]:
        assert "email" not in p
        assert "subject_id" not in p

    # Promote Alex to OWNER -> now original owner CAN be demoted to MEMBER
    promo = client.patch(
        f"/api/spaces/{sample_space.id}/memberships/{alex_mem['id']}",
        headers=auth_headers,
        json={"role_name": "OWNER"},
    )
    assert promo.status_code == 200
    assert promo.get_json()["role_name"] == "OWNER"

    demote_ok = client.patch(
        f"/api/spaces/{sample_space.id}/memberships/{owner_mem.id}",
        headers=alex_headers,
        json={"role_name": "MEMBER"},
    )
    assert demote_ok.status_code == 200
    assert demote_ok.get_json()["role_name"] == "MEMBER"


def test_revocation_profile_outcomes_archived_vs_keep_passive(
    client, db_session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles_and_owner(db_session, sample_space, sample_user)

    # Member A -> revoke with ARCHIVED (unassigns open tasks via ProfileLifecycleHook)
    mem_a = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-rev-a", "role_name": "MEMBER", "display_name": "Member A"},
    ).get_json()

    td = TaskDefinition(id=uuid.uuid4(), space_id=sample_space.id, title="Trash", base_points=10)
    db_session.add(td)
    db_session.flush()
    ti = TaskInstance(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=td.id,
        assigned_profile_id=uuid.UUID(mem_a["linked_profile_id"]),
        status="OPEN",
    )
    db_session.add(ti)
    db_session.commit()

    rev_a = client.post(
        f"/api/spaces/{sample_space.id}/memberships/{mem_a['id']}/revoke",
        headers=auth_headers,
        json={"profile_outcome": "ARCHIVED"},
    )
    assert rev_a.status_code == 200
    assert rev_a.get_json()["status"] == "REVOKED"
    assert rev_a.get_json()["linked_profile_status"] == "ARCHIVED"

    # Open task was cleanly unassigned synchronously
    db_session.expire_all()
    ti_after = db_session.get(TaskInstance, ti.id)
    assert ti_after.assigned_profile_id is None

    # Revoked member can no longer access Space (404 non-leak)
    denied = client.get(f"/api/spaces/{sample_space.id}/people", headers=_headers_for("sub-rev-a"))
    assert denied.status_code == 404

    # Member B -> revoke with KEEP_PASSIVE (remains ACTIVE passive household profile)
    mem_b = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-rev-b", "role_name": "MEMBER", "display_name": "Member B"},
    ).get_json()
    rev_b = client.post(
        f"/api/spaces/{sample_space.id}/memberships/{mem_b['id']}/revoke",
        headers=auth_headers,
        json={"profile_outcome": "KEEP_PASSIVE"},
    )
    assert rev_b.status_code == 200
    assert rev_b.get_json()["status"] == "REVOKED"
    assert rev_b.get_json()["linked_profile_id"] is None

    prof_b = db_session.get(MemberProfile, uuid.UUID(mem_b["linked_profile_id"]))
    assert prof_b is not None
    assert prof_b.status == "ACTIVE"
    assert prof_b.membership_id is None


def test_profile_link_unlink_and_od18_relink_guard(
    client, db_session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles_and_owner(db_session, sample_space, sample_user)

    # Create two passive RESIDENT profiles (Emma & Noah)
    emma = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Emma", "profile_kind": "RESIDENT"},
    ).get_json()
    noah = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Noah", "profile_kind": "RESIDENT"},
    ).get_json()

    # Grant membership linked directly to Emma
    mem = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={
            "subject_id": "sub-emma-teen",
            "role_name": "MEMBER",
            "link_profile_id": emma["id"],
        },
    )
    assert mem.status_code == 201
    mem_data = mem.get_json()
    assert mem_data["linked_profile_id"] == emma["id"]
    assert mem_data["original_profile_id"] == emma["id"]

    # Unlink Emma from the membership
    unlink_resp = client.post(
        f"/api/spaces/{sample_space.id}/people/{emma['id']}/unlink",
        headers=auth_headers,
    )
    assert unlink_resp.status_code == 200
    assert unlink_resp.get_json()["membership_id"] is None

    # OD-18: Attempting to relink Emma's membership to Noah (a DIFFERENT profile) MUST return 409 Conflict!
    relink_other = client.post(
        f"/api/spaces/{sample_space.id}/people/{noah['id']}/link",
        headers=auth_headers,
        json={"membership_id": mem_data["id"]},
    )
    assert relink_other.status_code == 409

    # Re-linking back to Emma (the SAME original_profile_id) succeeds (200)
    relink_same = client.post(
        f"/api/spaces/{sample_space.id}/people/{emma['id']}/link",
        headers=auth_headers,
        json={"membership_id": mem_data["id"]},
    )
    assert relink_same.status_code == 200
    assert relink_same.get_json()["membership_id"] == mem_data["id"]


def test_od21_lazy_guest_expiration_blocks_auth_and_renewal_restores(
    client, db_session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles_and_owner(db_session, sample_space, sample_user)

    # Create a temporary GUEST profile and link a membership to it
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    guest = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Visiting Aunt", "profile_kind": "GUEST", "expires_at": future},
    ).get_json()

    grant = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={
            "subject_id": "sub-guest-aunt",
            "role_name": "VIEWER",
            "link_profile_id": guest["id"],
        },
    )
    assert grant.status_code == 201
    guest_headers = _headers_for("sub-guest-aunt")

    # While active, guest can read Space
    ok_resp = client.get(f"/api/spaces/{sample_space.id}/people", headers=guest_headers)
    assert ok_resp.status_code == 200

    # Expire guest timestamp in DB (no cron needed — OD-21 lazy check)
    prof = db_session.get(MemberProfile, uuid.UUID(guest["id"]))
    prof.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    # Expired guest immediately receives 403 Forbidden
    expired_resp = client.get(f"/api/spaces/{sample_space.id}/people", headers=guest_headers)
    assert expired_resp.status_code == 403
    assert "expired" in expired_resp.get_json()["error"].lower()

    # OWNER renews guest expires_at -> guest immediately regains access
    renewed_ts = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    renew = client.patch(
        f"/api/spaces/{sample_space.id}/people/{guest['id']}",
        headers=auth_headers,
        json={"expires_at": renewed_ts},
    )
    assert renew.status_code == 200
    assert renew.get_json()["status"] == "ACTIVE"

    restored_resp = client.get(f"/api/spaces/{sample_space.id}/people", headers=guest_headers)
    assert restored_resp.status_code == 200


def test_od05_self_account_deletion_blocks_sole_owner_and_erases_member(
    client, db_session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles_and_owner(db_session, sample_space, sample_user)

    # Sole OWNER cannot self-delete account (409 Conflict)
    blocked = client.delete(
        f"/api/auth/account?space_id={sample_space.id}",
        headers=auth_headers,
        json={"erase_linked_profiles": True},
    )
    assert blocked.status_code == 409

    # Create a MEMBER with a ledger row, then self-delete their account
    mem = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={
            "subject_id": "sub-self-delete",
            "email": "delete.me@example.org",
            "role_name": "MEMBER",
            "display_name": "Leaving Member",
        },
    ).get_json()

    ledger_row = RewardLedger(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        member_profile_id=uuid.UUID(mem["linked_profile_id"]),
        points_delta=25,
        reason_code="MANUAL_ADJUSTMENT",
        reason="Historical points",
    )
    db_session.add(ledger_row)
    db_session.commit()

    del_headers = _headers_for("sub-self-delete")
    del_resp = client.delete(
        f"/api/auth/account?space_id={sample_space.id}",
        headers=del_headers,
        json={"erase_linked_profiles": True},
    )
    assert del_resp.status_code == 200
    del_body = del_resp.get_json()
    assert del_body["status"] == "erased"
    assert del_body["revoked_memberships"] == 1
    assert del_body["erased_profiles"] == 1

    # Verify UserAccount, SpaceMembership, MemberProfile, and append-only RewardLedger
    db_session.expire_all()
    acct = db_session.get(UserAccount, uuid.UUID(mem["user_account_id"]))
    assert acct.status == "ERASED"
    assert acct.subject_id is None
    assert acct.email is None
    assert acct.deleted_at is not None

    sm = db_session.get(SpaceMembership, uuid.UUID(mem["id"]))
    assert sm.status == "REVOKED"
    assert sm.user_account_id is None

    mp = db_session.get(MemberProfile, uuid.UUID(mem["linked_profile_id"]))
    assert mp.status == "ERASED"
    assert mp.display_name is None

    # Ledger row is preserved intact (never rewritten or deleted)
    rl = db_session.get(RewardLedger, ledger_row.id)
    assert rl is not None
    assert rl.points_delta == 25

    # Erased account cannot authenticate anymore
    after_auth = client.get(f"/api/spaces/{sample_space.id}/people", headers=del_headers)
    assert after_auth.status_code in (401, 404)

    # Audit events emitted contain zero PII
    evs = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id)
    ).scalars().all()
    for ev in evs:
        payload_str = str(ev.payload)
        assert "Leaving Member" not in payload_str
        assert "delete.me@example.org" not in payload_str
        assert "sub-self-delete" not in payload_str


def test_ppl060_reward_ledger_db_triggers_forbid_update_and_delete(
    db_session, sample_space: Space, sample_user: SpaceMembership
):
    prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    assert prof_id is not None
    entry = RewardLedger(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        member_profile_id=prof_id,
        points_delta=15,
        reason_code="MANUAL_ADJUSTMENT",
        reason="Immutable ledger test",
    )
    db_session.add(entry)
    db_session.commit()

    # Direct SQL UPDATE must be rejected by DB trigger
    with pytest.raises(DBAPIError) as exc_upd:
        db_session.execute(
            text("UPDATE reward_ledger SET points_delta = 999 WHERE id = :id"),
            {"id": entry.id.hex if db_session.get_bind().dialect.name == "sqlite" else str(entry.id)},
        )
    assert "append-only" in str(exc_upd.value).lower()
    db_session.rollback()

    # Direct SQL DELETE must be rejected by DB trigger
    with pytest.raises(DBAPIError) as exc_del:
        db_session.execute(
            text("DELETE FROM reward_ledger WHERE id = :id"),
            {"id": entry.id.hex if db_session.get_bind().dialect.name == "sqlite" else str(entry.id)},
        )
    assert "append-only" in str(exc_del.value).lower()
    db_session.rollback()


def test_migration_014_roundtrip_and_trigger_install(tmp_path: Path):
    db_file = tmp_path / "mig_014_test.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env.pop("TESTING", None)

    alembic_bin = Path(sys.executable).with_name("alembic.exe" if os.name == "nt" else "alembic")
    repo_root = Path(__file__).resolve().parent.parent

    subprocess.run([str(alembic_bin), "upgrade", "013_passive_rewards"], cwd=repo_root, env=env, check=True)
    subprocess.run([str(alembic_bin), "upgrade", "head"], cwd=repo_root, env=env, check=True)

    # Confirm triggers exist on reward_ledger after upgrade
    eng = create_engine(env["DATABASE_URL"])
    try:
        with eng.connect() as conn:
            triggers = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'reward_ledger'")
                ).fetchall()
            }
            assert "prevent_reward_ledger_update" in triggers
            assert "prevent_reward_ledger_delete" in triggers
    finally:
        eng.dispose()

    subprocess.run([str(alembic_bin), "downgrade", "013_passive_rewards"], cwd=repo_root, env=env, check=True)
    subprocess.run([str(alembic_bin), "upgrade", "head"], cwd=repo_root, env=env, check=True)
