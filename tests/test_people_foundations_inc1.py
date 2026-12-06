from __future__ import annotations

import os
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from flask.testing import FlaskClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event as sa_event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.module_registry import CORE_PLATFORM_MODULES, set_space_module_enabled
from app.database import bootstrap_production_database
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
from app.schemas.events import (
    MemberProfileArchivedPayload,
    MemberProfileCreatedPayload,
    MemberProfileErasedPayload,
    MemberProfileLinkedPayload,
    MemberProfileUnlinkedPayload,
    MemberProfileUpdatedPayload,
    SpaceMembershipGrantedPayload,
    SpaceMembershipRevokedPayload,
    SpaceMembershipRoleChangedPayload,
    UserAccountStatusChangedPayload,
)
from app.services.identity_service import (
    audit_legacy_identities,
    create_membership_with_identity,
    get_linked_profile_id_for_membership,
    set_user_account_status,
)


def _proxy_headers(subject: str) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-Subject": subject,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


# ==============================================================================
# D1 & D2 — Database Constraint & Composite Space-Scoped FK Verification
# (Runs against both SQLite with PRAGMA foreign_keys=ON and PostgreSQL 16 CI)
# ==============================================================================


def test_user_account_provider_subject_uniqueness_and_erased_nulls(db_session: Session):
    a1 = UserAccount(
        id=uuid.uuid4(),
        identity_provider="authentik-prod",
        subject_id="sub-123",
        email="alice@example.com",
        status="ACTIVE",
    )
    # Same subject_id under a DIFFERENT identity_provider is allowed (D1)
    a2 = UserAccount(
        id=uuid.uuid4(),
        identity_provider="dev-local",
        subject_id="sub-123",
        email="alice@example.com",
        status="ACTIVE",
    )
    # Multiple ERASED accounts with subject_id=NULL are allowed (partial unique index)
    e1 = UserAccount(id=uuid.uuid4(), identity_provider="authentik-prod", subject_id=None, status="ERASED")
    e2 = UserAccount(id=uuid.uuid4(), identity_provider="authentik-prod", subject_id=None, status="ERASED")
    db_session.add_all([a1, a2, e1, e2])
    db_session.commit()

    # Duplicate (identity_provider, subject_id) must raise IntegrityError
    dup = UserAccount(
        id=uuid.uuid4(),
        identity_provider="authentik-prod",
        subject_id="sub-123",
        status="ACTIVE",
    )
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_user_account_status_subject_check_constraint(db_session: Session):
    # ACTIVE account without subject_id must fail CHECK constraint
    bad_active = UserAccount(
        id=uuid.uuid4(),
        identity_provider="authentik-prod",
        subject_id=None,
        status="ACTIVE",
    )
    db_session.add(bad_active)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # ERASED account with non-null subject_id must fail CHECK constraint
    bad_erased = UserAccount(
        id=uuid.uuid4(),
        identity_provider="authentik-prod",
        subject_id="still-present",
        status="ERASED",
    )
    db_session.add(bad_erased)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_space_membership_composite_space_role_fk_and_active_account_invariant(
    db_session: Session, sample_space: Space
):
    other_space = Space(id=uuid.uuid4(), name="Foreign Space")
    db_session.add(other_space)
    db_session.flush()

    foreign_role = Role(id=uuid.uuid4(), space_id=other_space.id, name="OWNER")
    local_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
    acct = UserAccount(
        id=uuid.uuid4(),
        identity_provider="proxy-default",
        subject_id="sub-mem-fk",
        status="ACTIVE",
    )
    db_session.add_all([foreign_role, local_role, acct])
    db_session.commit()

    # Cross-Space role_id must be rejected at DB layer by composite FK (space_id, role_id)
    bad_mem = SpaceMembership(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        user_account_id=acct.id,
        role_id=foreign_role.id,
        status="ACTIVE",
    )
    db_session.add(bad_mem)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # ACTIVE membership with NULL user_account_id must fail CHECK constraint
    bad_active_mem = SpaceMembership(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        user_account_id=None,
        role_id=local_role.id,
        status="ACTIVE",
    )
    db_session.add(bad_active_mem)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # REVOKED membership with NULL user_account_id is allowed
    revoked_mem = SpaceMembership(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        user_account_id=None,
        role_id=local_role.id,
        status="REVOKED",
    )
    db_session.add(revoked_mem)
    db_session.commit()


def test_member_profile_composite_fk_passive_match_simple_and_erased_check(
    db_session: Session, sample_space: Space
):
    other_space = Space(id=uuid.uuid4(), name="Other Space")
    db_session.add(other_space)
    db_session.flush()

    other_role = Role(id=uuid.uuid4(), space_id=other_space.id, name="OWNER")
    acct = UserAccount(
        id=uuid.uuid4(),
        identity_provider="proxy-default",
        subject_id="sub-prof-fk",
        status="ACTIVE",
    )
    db_session.add_all([other_role, acct])
    db_session.flush()

    other_mem = SpaceMembership(
        id=uuid.uuid4(),
        space_id=other_space.id,
        user_account_id=acct.id,
        role_id=other_role.id,
        status="ACTIVE",
    )
    db_session.add(other_mem)
    db_session.commit()

    # Multiple passive profiles (membership_id=NULL) in sample_space succeed (MATCH SIMPLE + partial unique)
    p1 = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=None,
        display_name="Emma",
        profile_kind="RESIDENT",
        status="ACTIVE",
    )
    p2 = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=None,
        display_name="Grandma",
        profile_kind="GUEST",
        eligible_for_rotation=False,
        status="ACTIVE",
    )
    db_session.add_all([p1, p2])
    db_session.commit()

    # Cross-Space membership_id must fail composite FK (space_id, membership_id)
    bad_prof = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=other_mem.id,
        display_name="Cross Space",
        status="ACTIVE",
    )
    db_session.add(bad_prof)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # ERASED profile with non-null display_name must fail CHECK constraint
    bad_erased = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=None,
        display_name="Should Be Null",
        status="ERASED",
    )
    db_session.add(bad_erased)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_reward_ledger_reason_code_check_constraint(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    assert prof_id is not None
    bad_ledger = RewardLedger(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        member_profile_id=prof_id,
        points_delta=10,
        reason_code="INVALID_CODE",
        reason="Test",
    )
    db_session.add(bad_ledger)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ==============================================================================
# PPL-011 & PPL-012 — Alembic 010 -> 011 -> 012 Row-by-Row Backfill & Downgrade
# ==============================================================================


def test_alembic_011_and_012_backfill_row_by_row_and_downgrade(tmp_path: Path):
    db_file = tmp_path / "inc1_migration_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    repo_root = Path(__file__).resolve().parent.parent
    cfg = AlembicConfig(str(repo_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(repo_root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    with patch.dict(os.environ, {"DATABASE_URL": db_url, "PRP_IDENTITY_PROVIDER": "authentik-test"}):
        # 1. Upgrade to baseline 010_space_modules
        alembic_command.upgrade(cfg, "010_space_modules")

        engine = create_engine(db_url)
        s1_id, s2_id = uuid.uuid4(), uuid.uuid4()
        r1_owner, r1_viewer, r2_owner = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        u1_id, u_viewer_id, u2_same_sub_id, u_null_sub_id = (
            uuid.uuid4(),
            uuid.uuid4(),
            uuid.uuid4(),
            uuid.uuid4(),
        )
        ev_id, td_id, ti_id, rl_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

        with engine.begin() as conn:
            conn.execute(text("INSERT INTO spaces (id, name) VALUES (:id, :name)"), {"id": str(s1_id), "name": "Home"})
            conn.execute(text("INSERT INTO spaces (id, name) VALUES (:id, :name)"), {"id": str(s2_id), "name": "Cabin"})
            conn.execute(
                text("INSERT INTO roles (id, space_id, name) VALUES (:id, :sid, :name)"),
                [
                    {"id": str(r1_owner), "sid": str(s1_id), "name": "OWNER"},
                    {"id": str(r1_viewer), "sid": str(s1_id), "name": "VIEWER"},
                    {"id": str(r2_owner), "sid": str(s2_id), "name": "OWNER"},
                ],
            )
            conn.execute(
                text("INSERT INTO users (id, space_id, role_id, subject_id, email) VALUES (:id, :sid, :rid, :sub, :email)"),
                [
                    {"id": str(u1_id), "sid": str(s1_id), "rid": str(r1_owner), "sub": "sub-martin", "email": "martin@example.com"},
                    {"id": str(u_viewer_id), "sid": str(s1_id), "rid": str(r1_viewer), "sub": "sub-guest", "email": "guest@example.com"},
                    {"id": str(u2_same_sub_id), "sid": str(s2_id), "rid": str(r2_owner), "sub": "sub-martin", "email": "martin@example.com"},
                    {"id": str(u_null_sub_id), "sid": str(s1_id), "rid": str(r1_viewer), "sub": None, "email": "legacy@prp.local"},
                ],
            )
            conn.execute(
                text("INSERT INTO events (id, space_id, actor_id, event_type, payload) VALUES (:id, :sid, :aid, :et, :pl)"),
                {"id": str(ev_id), "sid": str(s1_id), "aid": str(u1_id), "et": "ITEM_CREATED", "pl": "{}"},
            )
            conn.execute(
                text(
                    "INSERT INTO task_definitions (id, space_id, title, estimated_minutes, difficulty_weight, base_points, "
                    "knowledge_status, knowledge_content, default_assignment_mode, default_assignee_id, is_archived) "
                    "VALUES (:id, :sid, 'Clean', 10, 1, 15, 'DRAFT', '{}', 'DIRECT', :uid, 0)"
                ),
                {"id": str(td_id), "sid": str(s1_id), "uid": str(u1_id)},
            )
            conn.execute(
                text(
                    "INSERT INTO task_instances (id, space_id, task_def_id, assigned_to, status) "
                    "VALUES (:id, :sid, :tdid, :uid, 'OPEN')"
                ),
                {"id": str(ti_id), "sid": str(s1_id), "tdid": str(td_id), "uid": str(u1_id)},
            )
            conn.execute(
                text(
                    "INSERT INTO reward_ledger (id, space_id, member_id, instance_id, points_delta, reason) "
                    "VALUES (:id, :sid, :mid, :iid, 15, 'Fullført: Clean')"
                ),
                {"id": str(rl_id), "sid": str(s1_id), "mid": str(u1_id), "iid": str(ti_id)},
            )

        # 2. Upgrade to head (011 + 012)
        alembic_command.upgrade(cfg, "head")

        with engine.connect() as conn:
            def _u(v):
                return uuid.UUID(str(v)) if v is not None else None

            # sub-martin consolidated into ONE UserAccount across both Spaces; sub-guest gets 1 -> total 2
            accts = conn.execute(text("SELECT id, identity_provider, subject_id FROM user_accounts")).all()
            assert len(accts) == 2
            assert all(r[1] == "authentik-test" for r in accts)

            # space_memberships preserves legacy users.id 1:1
            mems = {
                _u(r[0]): (_u(r[1]), r[2], _u(r[3]))
                for r in conn.execute(text("SELECT id, space_id, status, user_account_id FROM space_memberships")).all()
            }
            assert len(mems) == 4
            assert mems[u1_id][1] == "ACTIVE"
            assert mems[u2_same_sub_id][1] == "ACTIVE"
            assert mems[u1_id][2] == mems[u2_same_sub_id][2]  # same UserAccount!
            assert mems[u_null_sub_id][1] == "REVOKED"
            assert mems[u_null_sub_id][2] is None

            # member_profiles have fresh distinct UUIDs (never aliased to users.id) and viewer eligible_for_rotation=False
            profs = {
                _u(r[2]): (_u(r[0]), r[3], r[4])
                for r in conn.execute(
                    text("SELECT id, space_id, membership_id, display_name, eligible_for_rotation FROM member_profiles")
                ).all()
            }
            assert len(profs) == 4
            u1_prof_id = profs[u1_id][0]
            assert u1_prof_id != u1_id
            assert profs[u1_id][1] == "Martin"
            assert bool(profs[u1_id][2]) is True
            assert bool(profs[u_viewer_id][2]) is False

            # Task & RewardLedger profile references & reason_code backfilled accurately
            td_row = conn.execute(text("SELECT default_assignee_profile_id FROM task_definitions WHERE id = :id"), {"id": str(td_id)}).one()
            assert _u(td_row[0]) == u1_prof_id
            ti_row = conn.execute(text("SELECT assigned_profile_id FROM task_instances WHERE id = :id"), {"id": str(ti_id)}).one()
            assert _u(ti_row[0]) == u1_prof_id
            rl_row = conn.execute(text("SELECT member_profile_id, reason_code FROM reward_ledger WHERE id = :id"), {"id": str(rl_id)}).one()
            assert _u(rl_row[0]) == u1_prof_id
            assert rl_row[1] == "TASK_COMPLETED"

            # Events table remained bit-for-bit untouched
            ev_row = conn.execute(text("SELECT id, actor_id, event_type FROM events WHERE id = :id"), {"id": str(ev_id)}).one()
            assert (_u(ev_row[0]), _u(ev_row[1]), ev_row[2]) == (ev_id, u1_id, "ITEM_CREATED")

        engine.dispose()

        # 3. Clean downgrade back to 010 and re-upgrade to head
        alembic_command.downgrade(cfg, "010_space_modules")
        alembic_command.upgrade(cfg, "head")


# ==============================================================================
# PPL-010 — Pre-Flight Legacy Identity Audit
# ==============================================================================


def test_preflight_identity_audit_detects_blocking_anomalies(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    clean = audit_legacy_identities(db_session)
    assert clean["has_blocking_anomalies"] is False
    assert clean["blocking_count"] == 0

    # Add an unlinked membership (no UserAccount) and a synthetic @prp.local UserAccount
    role = db_session.execute(select(Role).where(Role.space_id == sample_space.id)).scalars().first()
    unlinked_mem = SpaceMembership(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        user_account_id=None,
        role_id=role.id,
        status="REVOKED",
    )
    synth_acct = UserAccount(
        id=uuid.uuid4(),
        identity_provider="proxy-default",
        subject_id="sub-synth-audit",
        email="orphan@prp.local",
        status="ACTIVE",
    )
    db_session.add_all([unlinked_mem, synth_acct])
    db_session.commit()

    dirty = audit_legacy_identities(db_session)
    assert dirty["has_blocking_anomalies"] is True
    assert len(dirty["null_subject_users"]) == 1
    assert len(dirty["synthetic_prp_local_emails"]) == 1


# ==============================================================================
# PPL-014, PPL-020, PPL-025 — Auth, Suspension, Revocation, 0-Membership & Bootstrap
# ==============================================================================


def test_suspended_account_rejected_and_reactivated(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    acct = sample_user.user_account
    assert acct is not None

    # Active -> 200
    res_ok = client.get(f"/api/spaces/{sample_space.id}/people", headers=_proxy_headers(sample_user.subject_id))
    assert res_ok.status_code == 200

    # Suspend -> 403 immediately
    set_user_account_status(db_session, acct.id, "SUSPENDED")
    db_session.commit()
    res_susp = client.get(f"/api/spaces/{sample_space.id}/people", headers=_proxy_headers(sample_user.subject_id))
    assert res_susp.status_code == 403
    assert "suspended" in res_susp.get_json()["error"].lower()

    # Reactivate -> 200 again
    set_user_account_status(db_session, acct.id, "ACTIVE")
    db_session.commit()
    res_react = client.get(f"/api/spaces/{sample_space.id}/people", headers=_proxy_headers(sample_user.subject_id))
    assert res_react.status_code == 200


def test_revoked_membership_returns_404_and_hidden_from_spaces_list(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    sample_user.status = "REVOKED"
    db_session.commit()

    # Cannot access Space (404, no leak!)
    res_space = client.get(f"/api/spaces/{sample_space.id}/people", headers=_proxy_headers(sample_user.subject_id))
    assert res_space.status_code == 404

    # Authenticated ACTIVE account with 0 active memberships gets empty spaces list (PPL-025)
    res_list = client.get("/api/spaces", headers=_proxy_headers(sample_user.subject_id))
    assert res_list.status_code == 200
    assert res_list.get_json()["spaces"] == []


def test_zero_membership_active_account_returns_empty_spaces_list(
    client: FlaskClient, db_session: Session
):
    acct = UserAccount(
        id=uuid.uuid4(),
        identity_provider="proxy-default",
        subject_id="sub-zero-spaces",
        email="newbie@example.com",
        status="ACTIVE",
    )
    db_session.add(acct)
    db_session.commit()

    res = client.get("/api/spaces", headers=_proxy_headers("sub-zero-spaces"))
    assert res.status_code == 200
    assert res.get_json() == {"spaces": []}


def test_create_space_and_bootstrap_auto_create_owner_profile_and_auth_me(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    # GET /api/auth/me exposes new Increment 1 fields cleanly
    me_res = client.get(
        f"/api/auth/me?space_id={sample_space.id}",
        headers=_proxy_headers(sample_user.subject_id),
    )
    assert me_res.status_code == 200
    me_body = me_res.get_json()
    assert me_body["membership_id"] == str(sample_user.id)
    assert me_body["profile_id"] is not None
    assert me_body["display_name"] == "Testuser"

    # POST /api/spaces auto-creates SpaceMembership + linked OWNER MemberProfile (OD-11)
    create_res = client.post(
        "/api/spaces",
        headers=_proxy_headers(sample_user.subject_id),
        json={"name": "Mountain Cabin"},
    )
    assert create_res.status_code == 201
    new_space_id = uuid.UUID(create_res.get_json()["id"])

    prof = db_session.execute(
        select(MemberProfile).where(MemberProfile.space_id == new_space_id)
    ).scalar_one_or_none()
    assert prof is not None
    assert prof.display_name == "Testuser"
    assert prof.membership_id is not None


# ==============================================================================
# PPL-021 & PPL-023 — Core People Directory API & Allowlist Event Schemas
# ==============================================================================


def test_people_directory_works_when_tasks_disabled_and_never_leaks_email_or_subject(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    assert "people" in CORE_PLATFORM_MODULES
    mem = sample_user
    prof = db_session.execute(
        select(MemberProfile).where(
            MemberProfile.space_id == sample_space.id,
            MemberProfile.membership_id == mem.id,
        )
    ).scalar_one()
    prof.display_name = "Martin"
    db_session.flush()
    # Add an ERASED profile linked to a revoked membership to test "Former member" null mapping
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add(viewer_role)
    db_session.flush()
    old_mem = SpaceMembership(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        user_account_id=None,
        role_id=viewer_role.id,
        status="REVOKED",
    )
    db_session.add(old_mem)
    db_session.flush()
    erased_prof = MemberProfile(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        membership_id=old_mem.id,
        display_name=None,
        profile_kind="RESIDENT",
        status="ERASED",
    )
    db_session.add(erased_prof)

    # Disable tasks module
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "tasks", False)
    db_session.commit()

    # /rewards/summary is blocked when tasks is disabled
    rew_res = client.get(
        f"/api/spaces/{sample_space.id}/rewards/summary",
        headers=_proxy_headers(sample_user.subject_id),
    )
    assert rew_res.status_code == 403
    assert rew_res.get_json()["code"] == "MODULE_DISABLED"

    # Core /people endpoint remains 100% functional
    ppl_res = client.get(
        f"/api/spaces/{sample_space.id}/people",
        headers=_proxy_headers(sample_user.subject_id),
    )
    assert ppl_res.status_code == 200
    body = ppl_res.get_json()
    assert len(body["people"]) == 1
    entry = body["people"][0]
    assert entry["id"] == str(prof.id)
    assert entry["display_name"] == "Martin"
    assert "email" not in entry
    assert "subject_id" not in entry
    assert body["actor_display_names"][str(mem.id)] == "Martin"
    assert body["actor_display_names"][str(old_mem.id)] is None

    # Unauthenticated -> 401; Cross-Space IDOR -> 404
    assert client.get(f"/api/spaces/{sample_space.id}/people").status_code == 401
    assert client.get(f"/api/spaces/{uuid.uuid4()}/people", headers=_proxy_headers(sample_user.subject_id)).status_code == 404


def test_people_event_allowlist_schemas_forbid_pii_and_extra_keys():
    # Valid pseudonymous payloads succeed
    valid_payloads = [
        MemberProfileCreatedPayload(profile_id=str(uuid.uuid4()), profile_kind="RESIDENT", is_linked=False),
        MemberProfileUpdatedPayload(profile_id=str(uuid.uuid4()), changed_fields=["display_name"]),
        MemberProfileArchivedPayload(profile_id=str(uuid.uuid4()), previous_status="ACTIVE"),
        MemberProfileErasedPayload(profile_id=str(uuid.uuid4()), previous_status="ARCHIVED"),
        SpaceMembershipGrantedPayload(membership_id=str(uuid.uuid4()), role_name="MEMBER"),
        SpaceMembershipRoleChangedPayload(membership_id=str(uuid.uuid4()), previous_role_name="MEMBER", new_role_name="OWNER"),
        SpaceMembershipRevokedPayload(membership_id=str(uuid.uuid4()), profile_outcome="ARCHIVED"),
        MemberProfileLinkedPayload(profile_id=str(uuid.uuid4()), membership_id=str(uuid.uuid4())),
        MemberProfileUnlinkedPayload(profile_id=str(uuid.uuid4()), previous_membership_id=str(uuid.uuid4())),
        UserAccountStatusChangedPayload(user_account_id=str(uuid.uuid4()), previous_status="ACTIVE", new_status="SUSPENDED"),
    ]
    for p in valid_payloads:
        dumped = p.model_dump()
        assert "email" not in dumped
        assert "display_name" not in dumped
        assert "subject_id" not in dumped

    # Extra PII keys must be rejected with ValidationError (extra="forbid")
    with pytest.raises(ValidationError):
        MemberProfileCreatedPayload(
            profile_id=str(uuid.uuid4()),
            profile_kind="RESIDENT",
            is_linked=False,
            display_name="Emma",  # type: ignore[call-arg]
        )
    with pytest.raises(ValidationError):
        SpaceMembershipGrantedPayload(
            membership_id=str(uuid.uuid4()),
            role_name="MEMBER",
            email="secret@example.com",  # type: ignore[call-arg]
        )
