"""
WP-07 Release Engineering, Migrations & Recovery Regression Tests (`RISK-003`, `TECH-003`, `DISC-015`).
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.services.identity_service import audit_legacy_identities

ROOT = Path(__file__).resolve().parents[1]


def test_risk003_pre_011_raw_sql_audit_mode():
    """
    `audit_legacy_identities` must inspect pre-011 databases (having `users` without `user_accounts`)
    using raw SQL instead of crashing with UndefinedTable.
    """
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE spaces (id TEXT PRIMARY KEY, name TEXT NOT NULL)"))
        conn.execute(text("CREATE TABLE roles (id TEXT PRIMARY KEY, space_id TEXT NOT NULL, name TEXT NOT NULL)"))
        conn.execute(
            text(
                "CREATE TABLE users ("
                "id TEXT PRIMARY KEY, space_id TEXT NOT NULL, role_id TEXT NOT NULL, "
                "subject_id TEXT, email TEXT NOT NULL)"
            )
        )
        conn.execute(text("CREATE TABLE events (id TEXT PRIMARY KEY, space_id TEXT NOT NULL, actor_id TEXT NOT NULL)"))
        sp_id = str(uuid.uuid4())
        r_owner = str(uuid.uuid4())
        u_owner = str(uuid.uuid4())
        u_missing_subj = str(uuid.uuid4())
        conn.execute(text("INSERT INTO spaces (id, name) VALUES (:id, 'Home')"), {"id": sp_id})
        conn.execute(
            text("INSERT INTO roles (id, space_id, name) VALUES (:id, :sp, 'OWNER')"),
            {"id": r_owner, "sp": sp_id},
        )
        conn.execute(
            text("INSERT INTO users (id, space_id, role_id, subject_id, email) VALUES (:id, :sp, :r, 'owner-sub', 'owner@example.com')"),
            {"id": u_owner, "sp": sp_id, "r": r_owner},
        )
        conn.execute(
            text("INSERT INTO users (id, space_id, role_id, subject_id, email) VALUES (:id, :sp, :r, NULL, 'legacy@prp.local')"),
            {"id": u_missing_subj, "sp": sp_id, "r": r_owner},
        )

    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as session:
        report = audit_legacy_identities(session)
        assert report["schema_mode"] == "pre_011_legacy"
        assert report["total_spaces"] == 1
        assert report["total_users"] == 2
        assert len(report["null_subject_users"]) == 1
        assert len(report["synthetic_prp_local_emails"]) == 1
        assert report["has_blocking_anomalies"] is True


def test_risk003_downgrade_015_refuses_lossy_data_unless_override(tmp_path):
    """
    Downgrading `015_drop_legacy_users` must fail closed when non-ACTIVE accounts or
    REVOKED memberships exist, unless `PRP_ALLOW_UNSAFE_DOWNGRADE=1` is explicitly set.
    """
    db_file = tmp_path / "downgrade_guard.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env.pop("PRP_ALLOW_UNSAFE_DOWNGRADE", None)

    alembic_cmd = [sys.executable, "-m", "alembic"]
    res_up = subprocess.run(alembic_cmd + ["upgrade", "head"], cwd=str(ROOT), env=env, capture_output=True, text=True)
    assert res_up.returncode == 0, res_up.stderr

    # Insert a SUSPENDED user_account so downgrade 015 would lose lifecycle state
    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO user_accounts (id, identity_provider, subject_id, email, status, created_at, updated_at) "
                "VALUES (:id, 'authentik-prod', 'susp-sub', 's@example.com', 'SUSPENDED', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {"id": uuid.uuid4().hex},
        )
    engine.dispose()

    res_down = subprocess.run(
        alembic_cmd + ["downgrade", "014_ledger_triggers_relink"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert res_down.returncode != 0
    assert "Refusing lossy downgrade of 015_drop_legacy_users" in (res_down.stderr + res_down.stdout)


def test_tech003_and_risk003_release_engineering_invariants():
    """
    Verify pinned production dependencies (without pytest), dev requirements,
    .gitignore/.dockerignore/.gitattributes hygiene, and backup/restore hardening.
    """
    req_prod = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    req_lines = [ln.strip() for ln in req_prod.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    assert len(req_lines) >= 10
    for ln in req_lines:
        assert "==" in ln, f"Unpinned dependency in requirements.txt: {ln}"
        assert not ln.lower().startswith("pytest"), "pytest must not be in production requirements.txt"

    req_dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "-r requirements.txt" in req_dev
    assert "pytest==" in req_dev
    assert "playwright==" in req_dev

    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".obsidian/" in gitignore

    gitattributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "*.sh text eol=lf" in gitattributes

    backup_sh = (ROOT / "scripts" / "backup_db.sh").read_text(encoding="utf-8")
    assert "BACKUP_MEDIA_REQUIRED" in backup_sh
    assert "media_dir_missing" in backup_sh

    verify_sh = (ROOT / "scripts" / "verify_restore.sh").read_text(encoding="utf-8")
    assert "prevent_event_truncate" in verify_sh
    assert "prevent_reward_ledger_truncate" in verify_sh
    assert "alembic_version" in verify_sh
    assert "PRP_VERIFY_FAIL" in verify_sh


def test_pg_dialect_for_update_of_space_memberships_and_service_module_check(
    db_session, sample_space, sample_user
):
    """
    PG16 CI regression guard:
    1. `select(SpaceMembership).with_for_update(of=SpaceMembership)` compiles to
       `FOR UPDATE OF space_memberships` on PostgreSQL (avoiding outer-join FOR UPDATE error).
    2. `receive_procurement_item` works outside a Flask request context (no `flask.g` crash)
       and raises `ModuleDisabledError` when the target domain module is disabled.
    """
    from decimal import Decimal
    from sqlalchemy import select
    from sqlalchemy.dialects import postgresql

    from app.core.module_registry import ModuleDisabledError, set_space_module_enabled
    from app.models.identity import SpaceMembership
    from app.models.inventory import Container
    from app.models.procurement import ProcurementItem
    from app.schemas.procurement import ReceiveProcurementItemRequest
    from app.services.procurement_service import receive_procurement_item

    compiled = str(
        select(SpaceMembership)
        .with_for_update(of=SpaceMembership)
        .compile(dialect=postgresql.dialect())
    )
    assert "FOR UPDATE OF space_memberships" in compiled

    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Pantry", container_type="LOCATION")
    db_session.add(c)
    db_session.flush()

    p_ok = ProcurementItem(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Oats",
        domain="FOOD",
        quantity=Decimal("1.00"),
        unit="kg",
        status="PURCHASED",
        preferred_container_id=c.id,
        created_by=sample_user.id,
    )
    p_blocked = ProcurementItem(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Flour",
        domain="FOOD",
        quantity=Decimal("1.00"),
        unit="kg",
        status="PURCHASED",
        preferred_container_id=c.id,
        created_by=sample_user.id,
    )
    db_session.add_all([p_ok, p_blocked])
    db_session.commit()

    # Succeeds directly in service layer without Flask request context
    out = receive_procurement_item(
        db_session,
        sample_space.id,
        sample_user.id,
        p_ok.id,
        ReceiveProcurementItemRequest(container_id=c.id),
    )
    assert out.status == "RECEIVED"

    # Raises pure service-layer ModuleDisabledError when food module is disabled
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "food", False)
    db_session.commit()
    with pytest.raises(ModuleDisabledError):
        receive_procurement_item(
            db_session,
            sample_space.id,
            sample_user.id,
            p_blocked.id,
            ReceiveProcurementItemRequest(container_id=c.id),
        )
    db_session.rollback()

