"""
WP-02 Stabilization Regression Tests — Identity & People Lifecycle Integrity.
Covers: BUG-004, BUG-011, BUG-012, DISC-002, DISC-010, Migration 016.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import MemberProfile, Role, Space, SpaceMembership, UserAccount
from app.services.identity_service import create_membership_with_identity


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
# BUG-004 — Historical identity misattribution & reverse OD-18 provenance
# ==============================================================================


def test_bug004_unlinked_profile_cannot_transfer_to_another_account_and_erased_cannot_reactivate(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)

    # Human A has membership + profile
    mem_a = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-human-a", "role_name": "MEMBER", "display_name": "Human A"},
    ).get_json()
    prof_a_id = mem_a["linked_profile_id"]

    # Revoke Human A with KEEP_PASSIVE -> prof_a is unlinked, mem_a.original_profile_id == prof_a_id
    rev_a = client.post(
        f"/api/spaces/{sample_space.id}/memberships/{mem_a['id']}/revoke",
        headers=auth_headers,
        json={"profile_outcome": "KEEP_PASSIVE"},
    )
    assert rev_a.status_code == 200

    # Attempt 1: Grant membership to Human B with link_profile_id=prof_a_id -> MUST fail 409 (DEC-004)
    grant_b = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-human-b", "role_name": "MEMBER", "link_profile_id": prof_a_id},
    )
    assert grant_b.status_code == 409

    # Attempt 2: Create Human B separately, unlink B's profile, try POST /people/prof_a/link -> 409
    mem_b = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-human-b2", "role_name": "MEMBER", "display_name": "Human B2"},
    ).get_json()
    client.post(f"/api/spaces/{sample_space.id}/people/{mem_b['linked_profile_id']}/unlink", headers=auth_headers)
    link_steal = client.post(
        f"/api/spaces/{sample_space.id}/people/{prof_a_id}/link",
        headers=auth_headers,
        json={"membership_id": mem_b["id"]},
    )
    assert link_steal.status_code == 409

    # Attempt 3: Erase prof_a, then try to reactivate mem_a -> MUST fail 409 (DEC-004)
    erase_a = client.post(f"/api/spaces/{sample_space.id}/people/{prof_a_id}/erase", headers=auth_headers)
    assert erase_a.status_code == 200
    reactivate_a = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-human-a", "role_name": "MEMBER"},
    )
    assert reactivate_a.status_code == 409


# ==============================================================================
# BUG-011 — Deliberately unlinked profiles are never recreated or silently relinked
# ==============================================================================


def test_bug011_deliberately_unlinked_profile_not_recreated_or_silently_relinked(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    roles = _seed_roles(db_session, sample_space)

    mem_data = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-unlink-test", "role_name": "MEMBER", "display_name": "Unlink Person"},
    ).get_json()
    prof_id = uuid.UUID(mem_data["linked_profile_id"])
    mem_id = uuid.UUID(mem_data["id"])

    # Deliberately unlink profile
    assert client.post(f"/api/spaces/{sample_space.id}/people/{prof_id}/unlink", headers=auth_headers).status_code == 200

    # Calling create_membership_with_identity again must NOT mint a duplicate profile
    before_count = len(
        db_session.execute(select(MemberProfile).where(MemberProfile.space_id == sample_space.id)).scalars().all()
    )
    create_membership_with_identity(
        session=db_session,
        space_id=sample_space.id,
        role_id=roles["MEMBER"].id,
        subject_id="sub-unlink-test",
    )
    db_session.commit()
    after_count = len(
        db_session.execute(select(MemberProfile).where(MemberProfile.space_id == sample_space.id)).scalars().all()
    )
    assert after_count == before_count

    # Revoke and reactivate without link_profile_id -> must NOT silently re-link or duplicate profile
    client.post(
        f"/api/spaces/{sample_space.id}/memberships/{mem_id}/revoke",
        headers=auth_headers,
        json={"profile_outcome": "KEEP_PASSIVE"},
    )
    react = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-unlink-test", "role_name": "MEMBER"},
    )
    assert react.status_code == 201
    assert react.get_json()["linked_profile_id"] is None
    final_count = len(
        db_session.execute(select(MemberProfile).where(MemberProfile.space_id == sample_space.id)).scalars().all()
    )
    assert final_count == before_count


# ==============================================================================
# BUG-012 — Account deletion without active Space membership / expired guest
# ==============================================================================


def test_bug012_account_deletion_works_for_zero_membership_and_expired_guest(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)

    # 1. 0-membership ACTIVE account can self-delete without ?space_id=
    zero_acct = UserAccount(
        id=uuid.uuid4(),
        identity_provider="proxy-default",
        subject_id="sub-zero-mem-delete",
        email="zero@example.org",
        status="ACTIVE",
    )
    db_session.add(zero_acct)
    db_session.commit()

    res_zero = client.delete(
        "/api/auth/account",
        headers=_headers("sub-zero-mem-delete"),
        json={"erase_linked_profiles": True},
    )
    assert res_zero.status_code == 200
    assert res_zero.get_json()["status"] == "erased"
    assert res_zero.get_json()["revoked_memberships"] == 0

    # 2. Expired GUEST can self-delete their own UserAccount without ?space_id=
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    guest = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Expired Guest Del", "profile_kind": "GUEST", "expires_at": future},
    ).get_json()
    mem = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-expired-del", "role_name": "VIEWER", "link_profile_id": guest["id"]},
    ).get_json()
    sm = db_session.get(SpaceMembership, uuid.UUID(mem["id"]))
    mp = db_session.get(MemberProfile, uuid.UUID(guest["id"]))
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    sm.access_expires_at = past
    mp.expires_at = past
    db_session.commit()

    res_exp = client.delete(
        "/api/auth/account",
        headers=_headers("sub-expired-del"),
        json={"erase_linked_profiles": True},
    )
    assert res_exp.status_code == 200
    assert res_exp.get_json()["erased_profiles"] == 1


# ==============================================================================
# DISC-002 & DISC-010 — VIEWER self-erase, idempotency, ARCHIVED/RESIDENT guards
# ==============================================================================


def test_disc002_and_disc010_viewer_self_erase_idempotency_and_profile_guards(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)

    # VIEWER can self-erase; membership is revoked, membership_id & expires_at cleared, repeat is idempotent 200
    viewer_mem = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-viewer-erase", "role_name": "VIEWER", "display_name": "Viewer Self"},
    ).get_json()
    v_prof_id = viewer_mem["linked_profile_id"]

    r_erase1 = client.post(
        f"/api/spaces/{sample_space.id}/people/{v_prof_id}/erase",
        headers=_headers("sub-viewer-erase"),
    )
    assert r_erase1.status_code == 200
    assert r_erase1.get_json()["status"] == "ERASED"
    assert r_erase1.get_json()["membership_id"] is None

    # Repeat erase by OWNER is idempotent 200 (05_PROFILE_LIFECYCLE.md:120)
    r_erase2 = client.post(
        f"/api/spaces/{sample_space.id}/people/{v_prof_id}/erase",
        headers=auth_headers,
    )
    assert r_erase2.status_code == 200

    # VIEWER membership was revoked on self-erase -> 404 on Space read
    assert client.get(f"/api/spaces/{sample_space.id}/people", headers=_headers("sub-viewer-erase")).status_code == 404

    # DISC-010: RESIDENT rejects expires_at; ARCHIVED rejects PATCH; /export returns effective status "EXPIRED"
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    r_res_exp = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Bad Resident", "profile_kind": "RESIDENT", "expires_at": future},
    )
    assert r_res_exp.status_code == 400

    passive = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Archivable", "profile_kind": "RESIDENT"},
    ).get_json()
    assert client.post(f"/api/spaces/{sample_space.id}/people/{passive['id']}/archive", headers=auth_headers).status_code == 200
    r_patch_arch = client.patch(
        f"/api/spaces/{sample_space.id}/people/{passive['id']}",
        headers=auth_headers,
        json={"eligible_for_rotation": False},
    )
    assert r_patch_arch.status_code == 400

    guest = client.post(
        f"/api/spaces/{sample_space.id}/people",
        headers=auth_headers,
        json={"display_name": "Export Guest", "profile_kind": "GUEST", "expires_at": future},
    ).get_json()
    mp = db_session.get(MemberProfile, uuid.UUID(guest["id"]))
    mp.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    exp_res = client.get(f"/api/spaces/{sample_space.id}/people/{guest['id']}/export", headers=auth_headers)
    assert exp_res.status_code == 200
    assert exp_res.get_json()["profile"]["status"] == "EXPIRED"


def test_migration_016_roundtrip_and_zero_drift(tmp_path: Path):
    project_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(project_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{(tmp_path / 'mig016.db').as_posix()}")

    command.upgrade(cfg, "head")
    command.check(cfg)
    command.downgrade(cfg, "015_drop_legacy_users")
    command.upgrade(cfg, "head")
    command.check(cfg)
