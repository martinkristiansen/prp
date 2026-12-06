"""
WP-01 Stabilization Regression Tests — Authentication & Authorization Integrity.
Covers: BUG-001, BUG-002, BUG-003, BUG-005, BUG-006, BUG-016, DISC-001, DISC-003, DISC-011.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import create_app
from app.core.auth import get_actor_id
from app.database import bootstrap_production_database, transfer_space_ownership
from app.models.events import Event
from app.models.identity import MemberProfile, Role, Space, SpaceMembership, UserAccount
from app.services.identity_service import create_membership_with_identity, set_user_account_status


def _headers(subject: str, *, use_remote_subject: bool = False) -> dict[str, str]:
    key = "Remote-Subject" if use_remote_subject else "Remote-User"
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        key: subject,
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


def _create_linked_guest(
    client: FlaskClient,
    space: Space,
    owner_headers: dict[str, str],
    subject_id: str,
    role_name: str = "MEMBER",
    expires_delta: timedelta = timedelta(days=2),
) -> tuple[dict, dict]:
    future = (datetime.now(timezone.utc) + expires_delta).isoformat()
    guest_prof = client.post(
        f"/api/spaces/{space.id}/people",
        headers=owner_headers,
        json={"display_name": f"Guest {subject_id}", "profile_kind": "GUEST", "expires_at": future},
    )
    assert guest_prof.status_code == 201, guest_prof.get_json()
    prof_data = guest_prof.get_json()

    mem_res = client.post(
        f"/api/spaces/{space.id}/memberships",
        headers=owner_headers,
        json={"subject_id": subject_id, "role_name": role_name, "link_profile_id": prof_data["id"]},
    )
    assert mem_res.status_code == 201, mem_res.get_json()
    return prof_data, mem_res.get_json()


# ==============================================================================
# BUG-001 — Guest expiration cannot be bypassed via erase, archive, or unlink
# ==============================================================================


def test_bug001_guest_expiration_not_bypassed_by_self_erase_archive_or_unlink(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)

    # 1. Self-erase BEFORE expiration revokes guest membership (DEC-003) and blocks access forever
    prof_e, mem_e = _create_linked_guest(client, sample_space, auth_headers, "sub-guest-erase")
    g_headers = _headers("sub-guest-erase")
    assert client.get(f"/api/spaces/{sample_space.id}/people", headers=g_headers).status_code == 200

    erase_res = client.post(f"/api/spaces/{sample_space.id}/people/{prof_e['id']}/erase", headers=g_headers)
    assert erase_res.status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/people", headers=g_headers).status_code in (403, 404)

    # 2. Archiving an expired guest profile does NOT restore access
    prof_a, mem_a = _create_linked_guest(client, sample_space, auth_headers, "sub-guest-archive")
    sm_a = db_session.get(SpaceMembership, uuid.UUID(mem_a["id"]))
    mp_a = db_session.get(MemberProfile, uuid.UUID(prof_a["id"]))
    past = datetime.now(timezone.utc) - timedelta(minutes=10)
    sm_a.access_expires_at = past
    mp_a.expires_at = past
    db_session.commit()

    assert client.get(f"/api/spaces/{sample_space.id}/people", headers=_headers("sub-guest-archive")).status_code == 403
    arch_res = client.post(f"/api/spaces/{sample_space.id}/people/{prof_a['id']}/archive", headers=auth_headers)
    assert arch_res.status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/people", headers=_headers("sub-guest-archive")).status_code == 403

    # 3. Unlinking an expired guest profile does NOT restore access
    prof_u, mem_u = _create_linked_guest(client, sample_space, auth_headers, "sub-guest-unlink")
    sm_u = db_session.get(SpaceMembership, uuid.UUID(mem_u["id"]))
    mp_u = db_session.get(MemberProfile, uuid.UUID(prof_u["id"]))
    sm_u.access_expires_at = past
    mp_u.expires_at = past
    db_session.commit()

    unlink_res = client.post(f"/api/spaces/{sample_space.id}/people/{prof_u['id']}/unlink", headers=auth_headers)
    assert unlink_res.status_code == 200
    assert client.get(f"/api/spaces/{sample_space.id}/people", headers=_headers("sub-guest-unlink")).status_code == 403


# ==============================================================================
# BUG-002 & DISC-003 — Expired & active guest Space enumeration / creation
# ==============================================================================


def test_bug002_and_disc003_guest_space_enumeration_and_creation_controls(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)
    prof, mem = _create_linked_guest(client, sample_space, auth_headers, "sub-guest-spaces", role_name="MEMBER")
    g_headers = _headers("sub-guest-spaces")

    # Active guest can see Space in GET /api/spaces, but CANNOT create new Spaces (DEC-002 / DISC-003)
    list_active = client.get("/api/spaces", headers=g_headers)
    assert list_active.status_code == 200
    assert len(list_active.get_json()["spaces"]) == 1

    create_active_guest = client.post("/api/spaces", headers=g_headers, json={"name": "Guest Space"})
    assert create_active_guest.status_code == 403

    # Expire guest -> excluded from GET /api/spaces and blocked on POST /api/spaces (BUG-002)
    sm = db_session.get(SpaceMembership, uuid.UUID(mem["id"]))
    mp = db_session.get(MemberProfile, uuid.UUID(prof["id"]))
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    sm.access_expires_at = past
    mp.expires_at = past
    db_session.commit()

    list_expired = client.get("/api/spaces", headers=g_headers)
    assert list_expired.status_code == 200
    assert list_expired.get_json()["spaces"] == []

    create_expired_guest = client.post("/api/spaces", headers=g_headers, json={"name": "Expired Guest Space"})
    assert create_expired_guest.status_code == 403


# ==============================================================================
# BUG-003 — Guest self-renewal & field-level profile edit authorization
# ==============================================================================


def test_bug003_guest_cannot_self_renew_or_edit_sensitive_profile_fields(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)
    prof, _ = _create_linked_guest(client, sample_space, auth_headers, "sub-guest-selfedit", role_name="MEMBER")
    g_headers = _headers("sub-guest-selfedit")

    far_future = (datetime.now(timezone.utc) + timedelta(days=3650)).isoformat()

    # Guest cannot self-renew expires_at
    r_exp = client.patch(
        f"/api/spaces/{sample_space.id}/people/{prof['id']}",
        headers=g_headers,
        json={"expires_at": far_future},
    )
    assert r_exp.status_code == 403

    # Guest cannot self-modify household_role or eligible_for_rotation
    r_role = client.patch(
        f"/api/spaces/{sample_space.id}/people/{prof['id']}",
        headers=g_headers,
        json={"household_role": "admin"},
    )
    assert r_role.status_code == 403

    r_rot = client.patch(
        f"/api/spaces/{sample_space.id}/people/{prof['id']}",
        headers=g_headers,
        json={"eligible_for_rotation": True},
    )
    assert r_rot.status_code == 403

    # Guest CAN update own display_name
    r_name = client.patch(
        f"/api/spaces/{sample_space.id}/people/{prof['id']}",
        headers=g_headers,
        json={"display_name": "Updated Guest Name"},
    )
    assert r_name.status_code == 200
    assert r_name.get_json()["display_name"] == "Updated Guest Name"

    # OWNER CAN extend guest expires_at
    r_owner = client.patch(
        f"/api/spaces/{sample_space.id}/people/{prof['id']}",
        headers=auth_headers,
        json={"expires_at": far_future},
    )
    assert r_owner.status_code == 200


# ==============================================================================
# BUG-005 — Production UUID fallback disabled & provider isolation
# ==============================================================================


def test_bug005_production_blocks_uuid_fallback_and_cross_provider_isolation(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    # 1. Remote-Subject NEVER falls back to SpaceMembership.id UUID (even in non-prod)
    res_sub_uuid = client.get(
        f"/api/spaces/{sample_space.id}/people",
        headers=_headers(str(sample_user.id), use_remote_subject=True),
    )
    assert res_sub_uuid.status_code == 401

    # 2. In production mode, BOTH Remote-Subject AND Remote-User reject SpaceMembership.id UUID
    with patch.dict(
        os.environ,
        {
            "APP_ENV": "production",
            "PRP_AUTH_MODE": "proxy",
            "PRP_PROXY_SECRET": "prod-secret-xyz",
            "PRP_ALLOWED_ORIGINS": "https://prp.example.com",
        },
    ):
        prod_headers = {
            "X-PRP-Proxy-Secret": "prod-secret-xyz",
            "Remote-User": str(sample_user.id),
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        }
        assert client.get(f"/api/spaces/{sample_space.id}/people", headers=prod_headers).status_code == 401
        assert client.get("/api/spaces", headers=prod_headers).status_code == 401

    # 3. PRP_ALLOW_LEGACY_UUID_AUTH=1 fails fast in production
    with patch.dict(
        os.environ,
        {
            "APP_ENV": "production",
            "PRP_AUTH_MODE": "proxy",
            "PRP_ALLOW_LEGACY_UUID_AUTH": "1",
            "PRP_ALLOWED_ORIGINS": "https://prp.example.com",
        },
    ):
        with pytest.raises(RuntimeError, match="PRP_ALLOW_LEGACY_UUID_AUTH"):
            create_app()

    # 4. Cross-provider UUID lookup is blocked even in non-production mode
    roles = _seed_roles(db_session, sample_space)
    _, other_prov_mem, _ = create_membership_with_identity(
        session=db_session,
        space_id=sample_space.id,
        role_id=roles["MEMBER"].id,
        subject_id="sub-other-idp",
        email="dup@example.com",
        identity_provider="other-idp",
    )
    db_session.commit()
    res_other_idp = client.get(
        f"/api/spaces/{sample_space.id}/people",
        headers=_headers(str(other_prov_mem.id)),
    )
    assert res_other_idp.status_code == 401


# ==============================================================================
# BUG-006 & DISC-001 — Effective last-OWNER protection
# ==============================================================================


def test_bug006_and_disc001_last_owner_ignores_suspended_and_blocks_invalid_promotions(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    _seed_roles(db_session, sample_space)

    # Grant second OWNER (Owner B), then suspend Owner B
    mem_b = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-owner-b", "role_name": "OWNER", "display_name": "Owner B"},
    ).get_json()
    set_user_account_status(db_session, uuid.UUID(mem_b["user_account_id"]), "SUSPENDED")
    db_session.commit()

    # Owner A (sole EFFECTIVE owner) CANNOT demote, revoke, or self-delete while Owner B is SUSPENDED
    demote = client.patch(
        f"/api/spaces/{sample_space.id}/memberships/{sample_user.id}",
        headers=auth_headers,
        json={"role_name": "MEMBER"},
    )
    assert demote.status_code == 409

    revoke = client.post(
        f"/api/spaces/{sample_space.id}/memberships/{sample_user.id}/revoke",
        headers=auth_headers,
        json={"profile_outcome": "ARCHIVED"},
    )
    assert revoke.status_code == 409

    delete_self = client.delete(
        "/api/auth/account",
        headers=_headers(sample_user.subject_id),
        json={"erase_linked_profiles": True},
    )
    assert delete_self.status_code == 409

    # enforce_last_owner=True blocks suspending sole effective owner
    with pytest.raises(RuntimeError, match="sole active OWNER"):
        set_user_account_status(db_session, sample_user.user_account_id, "SUSPENDED", enforce_last_owner=True)
    db_session.rollback()

    # DISC-001: Cannot grant membership to SUSPENDED account or promote GUEST to OWNER
    grant_susp = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-owner-b", "role_name": "MEMBER"},
    )
    assert grant_susp.status_code == 400

    _, guest_mem = _create_linked_guest(client, sample_space, auth_headers, "sub-guest-promo", role_name="MEMBER")
    promo_guest = client.patch(
        f"/api/spaces/{sample_space.id}/memberships/{guest_mem['id']}",
        headers=auth_headers,
        json={"role_name": "OWNER"},
    )
    assert promo_guest.status_code == 400


# ==============================================================================
# BUG-016 & DISC-011 — Administrative ownership transfer & get_actor_id
# ==============================================================================


def test_bug016_transfer_ownership_rejects_suspended_revoked_and_guest_targets(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    roles = _seed_roles(db_session, sample_space)
    engine = db_session.get_bind()

    # 1. Suspended target -> refused
    susp_acct, _, _ = create_membership_with_identity(
        session=db_session,
        space_id=sample_space.id,
        role_id=roles["MEMBER"].id,
        subject_id="sub-transfer-susp",
    )
    susp_acct.status = "SUSPENDED"
    db_session.commit()

    with pytest.raises(RuntimeError, match="SUSPENDED"):
        transfer_space_ownership(
            engine=engine,
            space_id=sample_space.id,
            current_owner_subject=sample_user.subject_id,
            new_owner_subject="sub-transfer-susp",
        )

    # 2. Revoked membership target -> refused
    _, rev_mem, _ = create_membership_with_identity(
        session=db_session,
        space_id=sample_space.id,
        role_id=roles["MEMBER"].id,
        subject_id="sub-transfer-revoked",
        status="REVOKED",
    )
    db_session.commit()

    with pytest.raises(RuntimeError, match="REVOKED"):
        transfer_space_ownership(
            engine=engine,
            space_id=sample_space.id,
            current_owner_subject=sample_user.subject_id,
            new_owner_subject="sub-transfer-revoked",
        )

    # 3. Guest target -> refused
    _, guest_mem, guest_prof = create_membership_with_identity(
        session=db_session,
        space_id=sample_space.id,
        role_id=roles["MEMBER"].id,
        subject_id="sub-transfer-guest",
    )
    guest_prof.profile_kind = "GUEST"
    guest_prof.expires_at = datetime.now(timezone.utc) + timedelta(days=1)
    guest_mem.access_expires_at = guest_prof.expires_at
    db_session.commit()

    with pytest.raises(RuntimeError, match="GUEST"):
        transfer_space_ownership(
            engine=engine,
            space_id=sample_space.id,
            current_owner_subject=sample_user.subject_id,
            new_owner_subject="sub-transfer-guest",
        )

    # 4. Valid active resident + active admin_actor_subject records admin_actor as event actor
    _, admin_mem, _ = create_membership_with_identity(
        session=db_session,
        space_id=sample_space.id,
        role_id=roles["MEMBER"].id,
        subject_id="sub-transfer-admin",
    )
    db_session.commit()

    res = transfer_space_ownership(
        engine=engine,
        space_id=sample_space.id,
        current_owner_subject=sample_user.subject_id,
        new_owner_subject="sub-transfer-new-owner",
        admin_actor_subject="sub-transfer-admin",
    )
    ev = db_session.get(Event, uuid.UUID(res["audit_event_id"]))
    assert ev is not None
    assert ev.actor_id == admin_mem.id
