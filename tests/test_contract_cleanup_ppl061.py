from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Event, Role, Space, SpaceMembership
from tests.helpers import create_test_member


def test_ppl061_legacy_users_table_and_columns_are_removed(db_session: Session):
    insp = inspect(db_session.get_bind())
    tables = set(insp.get_table_names())
    assert "users" not in tables

    td_cols = {c["name"] for c in insp.get_columns("task_definitions")}
    assert "default_assignee_id" not in td_cols
    assert "last_assigned_member_id" not in td_cols
    assert "default_assignee_profile_id" in td_cols
    assert "last_assigned_profile_id" in td_cols

    ti_cols = {c["name"] for c in insp.get_columns("task_instances")}
    assert "assigned_to" not in ti_cols
    assert "assigned_profile_id" in ti_cols

    rl_cols = {c["name"]: c for c in insp.get_columns("reward_ledger")}
    assert "member_id" not in rl_cols
    assert "member_profile_id" in rl_cols
    assert rl_cols["member_profile_id"]["nullable"] is False

    # All 7 actor/creator FKs reference space_memberships (never users)
    for tbl in (
        "events",
        "recipes",
        "meal_plan_entries",
        "item_templates",
        "media_attachments",
        "shopping_trips",
        "procurement_items",
    ):
        fks = insp.get_foreign_keys(tbl)
        assert not any(fk["referred_table"] == "users" for fk in fks), f"{tbl} still references users"
        assert any(fk["referred_table"] == "space_memberships" for fk in fks), f"{tbl} missing space_memberships FK"


def test_ppl061_events_composite_fk_blocks_cross_space_actor(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    other_space = Space(id=uuid.uuid4(), name="Other Space")
    db_session.add(other_space)
    db_session.flush()
    other_role = Role(id=uuid.uuid4(), space_id=other_space.id, name="OWNER")
    db_session.add(other_role)
    db_session.flush()
    other_member = create_test_member(
        db_session,
        space_id=other_space.id,
        role_id=other_role.id,
        subject_id="sub-other-space-actor",
    )
    db_session.commit()

    # Attempting to insert an Event in sample_space attributed to other_member MUST fail DB composite FK
    db_session.add(
        Event(
            id=uuid.uuid4(),
            space_id=sample_space.id,
            actor_id=other_member.id,
            event_type="CROSS_SPACE_TEST",
            payload={},
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_migration_015_roundtrip_preserves_triggers_and_zero_drift(tmp_path: Path):
    db_file = tmp_path / "mig_015_test.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env.pop("TESTING", None)

    alembic_bin = Path(sys.executable).with_name("alembic.exe" if os.name == "nt" else "alembic")
    repo_root = Path(__file__).resolve().parent.parent

    subprocess.run([str(alembic_bin), "upgrade", "014_ledger_triggers_relink"], cwd=repo_root, env=env, check=True)
    subprocess.run([str(alembic_bin), "upgrade", "head"], cwd=repo_root, env=env, check=True)
    subprocess.run([str(alembic_bin), "check"], cwd=repo_root, env=env, check=True)

    eng = create_engine(env["DATABASE_URL"])
    try:
        with eng.connect() as conn:
            insp = inspect(conn)
            assert "users" not in set(insp.get_table_names())
            ev_triggers = {
                r[0]
                for r in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'events'")
                ).fetchall()
            }
            rl_triggers = {
                r[0]
                for r in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'reward_ledger'")
                ).fetchall()
            }
            assert {"prevent_event_update", "prevent_event_delete"}.issubset(ev_triggers)
            assert {"prevent_reward_ledger_update", "prevent_reward_ledger_delete"}.issubset(rl_triggers)
    finally:
        eng.dispose()

    subprocess.run([str(alembic_bin), "downgrade", "014_ledger_triggers_relink"], cwd=repo_root, env=env, check=True)
    subprocess.run([str(alembic_bin), "upgrade", "head"], cwd=repo_root, env=env, check=True)
