import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from flask.testing import FlaskClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.models import (
    Container,
    Event,
    Item,
    RecurrenceRule,
    RewardLedger,
    Role,
    Space,
    TaskDefinition,
    TaskFollowUpRule,
    TaskInstance,
    TaskResourceRequirement,
    SpaceMembership,
)
from app.services.identity_service import get_linked_profile_id_for_membership
from tests.helpers import create_test_member
from app.services.task_seed_service import (
    HOUSEHOLD_FOLLOWUP_RULES,
    HOUSEHOLD_TASK_CATALOG,
    seed_household_tasks,
)
from app.services.task_service import (
    TaskCycleValidationError,
    add_follow_up_rule,
    calculate_base_points,
    complete_task_instance,
    create_quick_task,
    create_task_definition,
    promote_due_scheduled_instances,
    skip_task_instance,
    snooze_task_instance,
)


# ---------------------------------------------------------------------------
# WP-2: Models, CRUD, Alembic Migration & Append-Only RewardLedger
# ---------------------------------------------------------------------------

def test_alembic_upgrade_and_downgrade_task_migration(tmp_path, monkeypatch):
    """Verify Alembic upgrade to head and downgrade -1 cleanly creates and drops all 6 task tables."""
    db_file = tmp_path / "alembic_verify.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(project_root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(project_root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "004_task_system")
    eng = create_engine(db_url)
    tables_after_up = set(inspect(eng).get_table_names())
    expected_task_tables = {
        "task_definitions",
        "task_resource_requirements",
        "recurrence_rules",
        "task_follow_up_rules",
        "task_instances",
        "reward_ledger",
    }
    assert expected_task_tables.issubset(tables_after_up)

    command.downgrade(cfg, "003_data_integrity")
    tables_after_down = set(inspect(eng).get_table_names())
    assert expected_task_tables.isdisjoint(tables_after_down)
    assert {"spaces", "roles", "users", "events", "containers", "items"}.issubset(tables_after_down)

    command.upgrade(cfg, "head")
    tables_after_reup = set(inspect(eng).get_table_names())
    assert expected_task_tables.issubset(tables_after_reup)
    eng.dispose()


def test_task_models_crud_and_reward_ledger_immutability(
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
):
    """Verify CRUD across all 6 task/reward models and append-only protection on RewardLedger."""
    container = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Vaskerom",
        container_type="LOCATION",
    )
    db_session.add(container)
    db_session.flush()

    detergent = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Milo Ullvask",
        quantity=5.0,
        unit="dl",
        status="AVAILABLE",
    )
    db_session.add(detergent)
    db_session.flush()

    td_a = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Task A",
        container_id=container.id,
        asset_id=detergent.id,
        estimated_minutes=12,
        difficulty_weight=2,
        base_points=calculate_base_points(12, 2),
    )
    td_b = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Task B",
    )
    db_session.add_all([td_a, td_b])
    db_session.flush()

    req = TaskResourceRequirement(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=td_a.id,
        resource_id=detergent.id,
        quantity_needed=1.5,
        is_consumable=True,
    )
    rec = RecurrenceRule(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=td_a.id,
        mode="FLOATING",
        interval_days=7,
    )
    follow = TaskFollowUpRule(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        source_task_def_id=td_a.id,
        target_task_def_id=td_b.id,
        delay_minutes=30,
        due_window_minutes=60,
    )
    sample_prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    assert sample_prof_id is not None
    inst = TaskInstance(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=td_a.id,
        assigned_profile_id=sample_prof_id,
        status="OPEN",
    )
    db_session.add_all([req, rec, follow, inst])
    db_session.flush()

    ledger = RewardLedger(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        member_profile_id=sample_prof_id,
        instance_id=inst.id,
        points_delta=15,
        reason="Test reward",
    )
    db_session.add(ledger)
    db_session.commit()

    # Verify relationships
    loaded = db_session.execute(select(TaskDefinition).where(TaskDefinition.id == td_a.id)).scalar_one()
    assert loaded.base_points == 15
    assert loaded.recurrence_rule.interval_days == 7
    assert len(loaded.resource_requirements) == 1
    assert len(loaded.follow_up_rules) == 1

    # Verify RewardLedger append-only invariant
    ledger.points_delta = 999
    with pytest.raises(RuntimeError, match="RewardLedger is append-only"):
        db_session.commit()
    db_session.rollback()

    reloaded_ledger = db_session.execute(select(RewardLedger).where(RewardLedger.id == ledger.id)).scalar_one()
    db_session.delete(reloaded_ledger)
    with pytest.raises(RuntimeError, match="RewardLedger is append-only"):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# WP-3: Service Layer (Recurrence, Chaining, DAG, Skip/Snooze, Round-Robin, Consumables)
# ---------------------------------------------------------------------------

def test_floating_vs_fixed_recurrence_engine(
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
):
    """Verify FLOATING calculates next due_at from completed_at, while FIXED uses scheduled due_at + RRULE."""
    t_start = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    # 1. FLOATING (4 days)
    td_float, inst_float = create_task_definition(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        payload={
            "title": "Floating Task",
            "create_immediate_instance": True,
            "initial_due_at": t_start,
            "recurrence_rule": {"mode": "FLOATING", "interval_days": 4},
        },
        now=t_start,
    )
    assert inst_float is not None
    # Complete 2 days late -> next due_at should be completed_at + 4 days (Nov 7)
    completed_late = t_start + timedelta(days=2)
    res_float = complete_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=inst_float.id,
        member_id=sample_user.id,
        now=completed_late,
    )
    next_float = res_float["next_recurrence_instance"]
    assert next_float is not None
    assert next_float.due_at.replace(tzinfo=timezone.utc) == completed_late + timedelta(days=4)

    # 2. FIXED (Every Sunday: FREQ=WEEKLY;BYDAY=SU)
    sunday_due = datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc)  # 2026-11-01 is Sunday
    td_fixed, inst_fixed = create_task_definition(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        payload={
            "title": "Fixed Sunday Task",
            "create_immediate_instance": True,
            "initial_due_at": sunday_due,
            "recurrence_rule": {"mode": "FIXED", "rrule_string": "FREQ=WEEKLY;BYDAY=SU"},
        },
        now=sunday_due,
    )
    # Complete on Monday Nov 2 -> next due_at is STILL next Sunday Nov 8 18:00 UTC!
    monday_comp = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
    res_fixed = complete_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=inst_fixed.id,
        member_id=sample_user.id,
        now=monday_comp,
    )
    next_fixed = res_fixed["next_recurrence_instance"]
    assert next_fixed is not None
    assert next_fixed.due_at.replace(tzinfo=timezone.utc) == datetime(2026, 11, 8, 18, 0, tzinfo=timezone.utc)


def test_laundry_3_stage_chain_promotion_and_deadline_bonus(
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
):
    """
    Verify complete laundry chain:
    Start vask (40 grader) -> 120 min SCHEDULED -> promote -> Heng opp (with +20% bonus) -> 1440 min SCHEDULED -> Brett tøy (BOUNTY_POOL).
    Also verifies parallel chaining from Tørke i trommel.
    """
    seed_household_tasks(db_session, sample_space.id, actor_id=sample_user.id, spawn_initial_instances=False)
    db_session.flush()

    wash_def = db_session.execute(
        select(TaskDefinition).where(
            TaskDefinition.space_id == sample_space.id,
            TaskDefinition.title == "Vaske daglig mørkt / farget tøy (40 grader)",
        )
    ).scalar_one()

    sample_prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    assert sample_prof_id is not None

    t0 = datetime(2026, 11, 10, 10, 0, tzinfo=timezone.utc)
    inst1 = TaskInstance(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        task_def_id=wash_def.id,
        assigned_profile_id=sample_prof_id,
        status="OPEN",
        available_at=t0,
    )
    db_session.add(inst1)
    db_session.flush()

    # Stage 1 complete -> spawns SCHEDULED "Henge opp våt klesvask på stativ" (+120 min, due +60 min, INHERIT_PREVIOUS)
    res1 = complete_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=inst1.id,
        member_id=sample_user.id,
        now=t0,
    )
    assert res1["points_earned"] == wash_def.base_points
    assert res1["bonus_applied"] is False
    assert len(res1["spawned_follow_ups"]) == 1

    hang_inst = res1["spawned_follow_ups"][0]
    assert hang_inst.status == "SCHEDULED"
    assert hang_inst.assigned_profile_id == sample_prof_id
    assert hang_inst.parent_instance_id == inst1.id
    assert hang_inst.chain_root_id == inst1.id
    assert hang_inst.available_at.replace(tzinfo=timezone.utc) == t0 + timedelta(minutes=120)
    assert hang_inst.due_at.replace(tzinfo=timezone.utc) == t0 + timedelta(minutes=180)

    # Not ready yet at +90 min
    promoted_early = promote_due_scheduled_instances(db_session, sample_space.id, now=t0 + timedelta(minutes=90))
    assert promoted_early == []
    assert hang_inst.status == "SCHEDULED"

    # Ready at +120 min
    t_hang_ready = t0 + timedelta(minutes=120)
    promoted = promote_due_scheduled_instances(db_session, sample_space.id, now=t_hang_ready)
    assert [p.id for p in promoted] == [hang_inst.id]
    assert hang_inst.status == "OPEN"

    # Stage 2 complete within due_at (+150 min <= +180 min) -> earns +20% bonus!
    t_hang_done = t0 + timedelta(minutes=150)
    hang_def = db_session.execute(
        select(TaskDefinition).where(TaskDefinition.id == hang_inst.task_def_id)
    ).scalar_one()
    res2 = complete_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=hang_inst.id,
        member_id=sample_user.id,
        now=t_hang_done,
    )
    expected_bonus_pts = int(round(hang_def.base_points * 1.20))
    assert res2["bonus_applied"] is True
    assert res2["points_earned"] == expected_bonus_pts
    assert len(res2["spawned_follow_ups"]) == 1

    fold_inst = res2["spawned_follow_ups"][0]
    assert fold_inst.status == "SCHEDULED"
    assert fold_inst.assigned_profile_id is None  # BOUNTY_POOL
    assert fold_inst.parent_instance_id == hang_inst.id
    assert fold_inst.chain_root_id == inst1.id
    assert fold_inst.available_at.replace(tzinfo=timezone.utc) == t_hang_done + timedelta(minutes=1440)

    # Promote at +1440 min -> OPEN in bounty pool
    promoted_fold = promote_due_scheduled_instances(
        db_session, sample_space.id, now=t_hang_done + timedelta(minutes=1440)
    )
    assert [p.id for p in promoted_fold] == [fold_inst.id]
    assert fold_inst.status == "OPEN"


def test_dag_cycle_detection_rejects_cycles(
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
):
    """Verify DFS DAG check rejects A -> A and A -> B -> C -> A."""
    td_a, _ = create_quick_task(db_session, sample_space.id, sample_user.id, "Node A", create_immediate_instance=False)
    td_b, _ = create_quick_task(db_session, sample_space.id, sample_user.id, "Node B", create_immediate_instance=False)
    td_c, _ = create_quick_task(db_session, sample_space.id, sample_user.id, "Node C", create_immediate_instance=False)

    # Self-loop A -> A
    with pytest.raises(TaskCycleValidationError):
        add_follow_up_rule(db_session, sample_space.id, sample_user.id, td_a.id, td_a.id)

    # Valid A -> B -> C
    add_follow_up_rule(db_session, sample_space.id, sample_user.id, td_a.id, td_b.id)
    add_follow_up_rule(db_session, sample_space.id, sample_user.id, td_b.id, td_c.id)

    # Invalid C -> A
    with pytest.raises(TaskCycleValidationError):
        add_follow_up_rule(db_session, sample_space.id, sample_user.id, td_c.id, td_a.id)


def test_skip_breaks_chain_and_snooze_preserves_instance(
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
):
    """Verify SKIPPED gives 0 points, spawns next recurrence, and breaks follow-ups; SNOOZED moves due_at without duplicating."""
    t0 = datetime(2026, 11, 5, 9, 0, tzinfo=timezone.utc)
    td_src, inst_src = create_task_definition(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        payload={
            "title": "Source Task",
            "create_immediate_instance": True,
            "initial_due_at": t0,
            "recurrence_rule": {"mode": "FLOATING", "interval_days": 5},
        },
        now=t0,
    )
    td_tgt, _ = create_quick_task(
        db_session, sample_space.id, sample_user.id, "FollowUp Target", create_immediate_instance=False
    )
    add_follow_up_rule(db_session, sample_space.id, sample_user.id, td_src.id, td_tgt.id, delay_minutes=10)

    # Snooze first
    snoozed = snooze_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=inst_src.id,
        actor_id=sample_user.id,
        snooze_minutes=120,
        now=t0,
    )
    assert snoozed.status == "SNOOZED"
    assert snoozed.due_at.replace(tzinfo=timezone.utc) == t0 + timedelta(minutes=120)
    all_instances = db_session.execute(
        select(TaskInstance).where(TaskInstance.space_id == sample_space.id)
    ).scalars().all()
    assert len(all_instances) == 1  # No duplicate spawned

    # Now skip
    skip_res = skip_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=inst_src.id,
        actor_id=sample_user.id,
        reason="Not needed today",
        now=t0 + timedelta(hours=1),
    )
    assert skip_res["points_earned"] == 0
    assert inst_src.status == "SKIPPED"
    # Recurrence spawned
    assert skip_res["next_recurrence_instance"] is not None
    # Follow-up chain broken: zero instances of td_tgt exist
    tgt_instances = db_session.execute(
        select(TaskInstance).where(TaskInstance.task_def_id == td_tgt.id)
    ).scalars().all()
    assert tgt_instances == []
    # Zero ledger points awarded
    ledger_rows = db_session.execute(select(RewardLedger).where(RewardLedger.space_id == sample_space.id)).scalars().all()
    assert ledger_rows == []


def test_round_robin_and_consumable_inventory_deduction(
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
):
    """
    Verify:
    - ROUND_ROBIN rotates fairly across household members in space_id.
    - Completing a task with is_consumable=True automatically deducts Item.quantity, sets CONSUMED at 0, and emits ITEM_UPDATED.
    - Non-consumable tools (is_consumable=False) are NOT deducted.
    """
    member_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
    db_session.add(member_role)
    db_session.flush()

    member2 = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=member_role.id,
        subject_id="sub-member-2",
        email="member2@example.com",
    )
    loc = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Bod", container_type="LOCATION")
    db_session.add(loc)
    db_session.flush()

    pods = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=loc.id,
        name="Oppvasktabletter",
        quantity=2.0,
        unit="pcs",
        status="AVAILABLE",
    )
    brush = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=loc.id,
        name="Oppvaskbørste",
        quantity=1.0,
        unit="pcs",
        status="AVAILABLE",
    )
    db_session.add_all([pods, brush])
    db_session.flush()

    td, inst1 = create_task_definition(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        payload={
            "title": "Kjør oppvaskmaskin",
            "default_assignment_mode": "ROUND_ROBIN",
            "create_immediate_instance": True,
            "recurrence_rule": {"mode": "FLOATING", "interval_days": 1},
            "resource_requirements": [
                {"resource_id": pods.id, "quantity_needed": 2, "is_consumable": True},
                {"resource_id": brush.id, "quantity_needed": 1, "is_consumable": False},
            ],
        },
    )
    p1 = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    p2 = get_linked_profile_id_for_membership(db_session, sample_space.id, member2.id)
    assert p1 is not None and p2 is not None

    assert inst1 is not None
    first_assignee_prof = inst1.assigned_profile_id
    assert first_assignee_prof in {p1, p2}

    res = complete_task_instance(
        session=db_session,
        space_id=sample_space.id,
        instance_id=inst1.id,
        actor_id=sample_user.id,
        beneficiary_profile_id=first_assignee_prof,
    )
    inst2 = res["next_recurrence_instance"]
    assert inst2 is not None
    assert inst2.assigned_profile_id in {p1, p2}
    assert inst2.assigned_profile_id != first_assignee_prof

    # Check inventory auto-deduction
    db_session.refresh(pods)
    db_session.refresh(brush)
    assert float(pods.quantity) == 0.0
    assert pods.status == "CONSUMED"
    assert float(brush.quantity) == 1.0
    assert brush.status == "AVAILABLE"

    item_events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id, Event.event_type == "ITEM_UPDATED")
    ).scalars().all()
    assert len(item_events) == 1
    assert item_events[0].payload["item_id"] == str(pods.id)
    assert item_events[0].payload["updates"]["status"] == "CONSUMED"


# ---------------------------------------------------------------------------
# WP-4: REST API Integration Tests (Space Isolation, KCS, Chaining, Rewards)
# ---------------------------------------------------------------------------

def test_api_end_to_end_task_lifecycle_and_kcs_enrichment(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict,
):
    """End-to-end HTTP lifecycle: quick capture -> complete w/ KCS -> chained scheduled -> promote -> claim -> redeem."""
    # 1. Quick Capture via canonical route
    res_quick = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=auth_headers,
        json={"title": "Rense filter i tørketrommel", "create_immediate_instance": True},
    )
    assert res_quick.status_code == 201
    def1 = res_quick.get_json()
    assert def1["knowledge_status"] == "DRAFT"
    assert def1["immediate_instance"] is not None
    inst1_id = def1["immediate_instance"]["id"]

    # 2. Create a follow-up definition and attach rule via follow-ups endpoint
    res_def2 = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=auth_headers,
        json={"title": "Støvsuge vaskerom", "estimated_minutes": 10, "difficulty_weight": 2},
    )
    assert res_def2.status_code == 201
    def2_id = res_def2.get_json()["id"]

    res_fu = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{def1['id']}/follow-ups",
        headers=auth_headers,
        json={
            "target_task_def_id": def2_id,
            "delay_minutes": 0,
            "due_window_minutes": 60,
            "assignment_mode": "BOUNTY_POOL",
        },
    )
    assert res_fu.status_code == 201

    # Circular rule attempt (def2 -> def1) must return 400 Bad Request
    res_cycle = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{def2_id}/follow-ups",
        headers=auth_headers,
        json={"target_task_def_id": def1["id"]},
    )
    assert res_cycle.status_code == 400
    assert "Circular dependency" in res_cycle.get_json()["error"]

    # 3. Complete inst1 with inline KCS updates
    res_comp = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst1_id}/complete",
        headers=auth_headers,
        json={
            "actual_minutes": 15,
            "update_estimate": True,
            "append_step": "Åpne nedre luke og børst kondensator",
            "append_pitfall": "Aldri bruk skarp skrutrekker på kjøleribbene",
            "mark_verified": True,
        },
    )
    assert res_comp.status_code == 200
    comp_data = res_comp.get_json()
    assert comp_data["points_earned"] == 10  # base_points before completion
    assert len(comp_data["spawned_follow_ups"]) == 1
    follow_inst_id = comp_data["spawned_follow_ups"][0]["id"]

    # Verify TaskDefinition updated inline
    res_get_def1 = client.get(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{def1['id']}",
        headers=auth_headers,
    )
    assert res_get_def1.status_code == 200
    updated_def1 = res_get_def1.get_json()
    assert updated_def1["knowledge_status"] == "VERIFIED"
    assert updated_def1["estimated_minutes"] == 15
    assert "Åpne nedre luke og børst kondensator" in updated_def1["knowledge_content"]["steps"]
    assert "Aldri bruk skarp skrutrekker på kjøleribbene" in updated_def1["knowledge_content"]["pitfalls"]

    # 4. Bounty pool lists spawned follow-up, then claim & complete with +20% bonus
    res_bounty = client.get(
        f"/api/tasks/instances?space_id={sample_space.id}&view=bounty_pool",
        headers=auth_headers,
    )
    assert res_bounty.status_code == 200
    bounty_ids = [item["id"] for item in res_bounty.get_json()]
    assert follow_inst_id in bounty_ids

    res_claim = client.post(
        f"/api/tasks/instances/{follow_inst_id}/claim?space_id={sample_space.id}",
        headers=auth_headers,
        json={},
    )
    assert res_claim.status_code == 200
    assert res_claim.get_json()["assigned_to"] == str(sample_user.id)

    res_comp2 = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{follow_inst_id}/complete",
        headers=auth_headers,
        json={"actual_minutes": 8},
    )
    assert res_comp2.status_code == 200
    # def2 had 10 min * 1.25 = 12.5 -> round(12.5) = 12 (Python round-to-even), * 1.20 = 14.4 -> 14
    expected_def2_base = calculate_base_points(10, 2)
    expected_def2_bonus = int(round(expected_def2_base * 1.20))
    assert res_comp2.get_json()["bonus_applied"] is True
    assert res_comp2.get_json()["points_earned"] == expected_def2_bonus

    # 5. Rewards summary and redeem
    res_sum = client.get(f"/api/rewards/summary?space_id={sample_space.id}", headers=auth_headers)
    assert res_sum.status_code == 200
    sum_data = res_sum.get_json()
    member_bal = next(m["balance"] for m in sum_data["members"] if m["member_id"] == str(sample_user.id))
    assert member_bal == 10 + expected_def2_bonus

    res_redeem = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=auth_headers,
        json={"points": 5, "reason": "Kaffe & kake"},
    )
    assert res_redeem.status_code == 201
    assert res_redeem.get_json()["new_balance"] == 10 + expected_def2_bonus - 5

    # Over-redeem rejected with 400
    res_over = client.post(
        f"/api/spaces/{sample_space.id}/rewards/redeem",
        headers=auth_headers,
        json={"points": 9999, "reason": "Too expensive"},
    )
    assert res_over.status_code == 400


def test_task_space_isolation_and_rbac_enforcement(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict,
):
    """Verify cross-space access returns 404 and VIEWER role is rejected with 403 on write endpoints."""
    other_space = Space(id=uuid.uuid4(), name="Other Household")
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add_all([other_space, viewer_role])
    db_session.flush()

    viewer_user = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-viewer",
        email="viewer@example.com",
    )
    db_session.commit()

    # Cross-space access rejected with 404
    res_cross = client.get(f"/api/spaces/{other_space.id}/tasks/definitions", headers=auth_headers)
    assert res_cross.status_code == 404

    # VIEWER write rejected with 403
    viewer_headers = {
        **auth_headers,
        "Remote-User": str(viewer_user.id),
    }
    res_viewer_post = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=viewer_headers,
        json={"title": "Unauthorized Task"},
    )
    assert res_viewer_post.status_code == 403


# ---------------------------------------------------------------------------
# WP-5: Idempotent Seed Catalog
# ---------------------------------------------------------------------------

def test_seed_household_tasks_is_idempotent(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict,
):
    """Running seed_household_tasks multiple times creates exactly 23 definitions and 10 follow-up rules with zero duplicates."""
    stats1 = seed_household_tasks(db_session, sample_space.id, actor_id=sample_user.id)
    db_session.commit()
    assert stats1["created_definitions"] == len(HOUSEHOLD_TASK_CATALOG) == 23
    assert stats1["created_follow_up_rules"] == len(HOUSEHOLD_FOLLOWUP_RULES) == 10

    # Second run via service
    stats2 = seed_household_tasks(db_session, sample_space.id, actor_id=sample_user.id)
    db_session.commit()
    assert stats2["created_definitions"] == 0
    assert stats2["created_follow_up_rules"] == 0
    assert stats2["created_initial_instances"] == 0

    # Third run via REST endpoint
    res_seed = client.post(f"/api/spaces/{sample_space.id}/tasks/seed", headers=auth_headers, json={})
    assert res_seed.status_code == 200
    assert res_seed.get_json()["created_definitions"] == 0

    defs_count = len(
        db_session.execute(select(TaskDefinition).where(TaskDefinition.space_id == sample_space.id)).scalars().all()
    )
    rules_count = len(
        db_session.execute(select(TaskFollowUpRule).where(TaskFollowUpRule.space_id == sample_space.id)).scalars().all()
    )
    assert defs_count == 23
    assert rules_count == 10


def test_parallel_dryer_chain_and_http_snooze_skip_trigger_endpoints(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict,
):
    """
    Verify parallel chaining from 'Tørke håndklær og sengetøy i trommel' spawns TWO follow-ups,
    and verify /api/tasks/... trigger, patch, snooze, skip, and scheduled_waiting views via HTTP.
    """
    seed_household_tasks(db_session, sample_space.id, actor_id=sample_user.id, spawn_initial_instances=False)
    db_session.commit()

    # Fetch definitions via alias route with ?space_id=
    res_defs = client.get(f"/api/tasks/definitions?space_id={sample_space.id}&category=Klesvask", headers=auth_headers)
    assert res_defs.status_code == 200
    defs = res_defs.get_json()
    dryer_def = next(d for d in defs if d["title"] == "Tørke håndklær og sengetøy i trommel")

    # Patch definition summary via alias route
    res_patch = client.patch(
        f"/api/tasks/definitions/{dryer_def['id']}?space_id={sample_space.id}",
        headers=auth_headers,
        json={"summary": "Kjør tørketrommel med tørkeballer"},
    )
    assert res_patch.status_code == 200
    assert res_patch.get_json()["summary"] == "Kjør tørketrommel med tørkeballer"

    # Trigger immediate instance
    res_trig = client.post(
        f"/api/tasks/definitions/{dryer_def['id']}/trigger?space_id={sample_space.id}",
        headers=auth_headers,
        json={},
    )
    assert res_trig.status_code == 201
    dryer_inst_id = res_trig.get_json()["id"]

    # Complete -> spawns BOTH 'Ta ned tørt tøy...' (BOUNTY_POOL) AND 'Tømme lofilter...' (INHERIT_PREVIOUS)
    res_comp = client.post(
        f"/api/tasks/instances/{dryer_inst_id}/complete?space_id={sample_space.id}",
        headers=auth_headers,
        json={"actual_minutes": 5},
    )
    assert res_comp.status_code == 200
    follow_ups = res_comp.get_json()["spawned_follow_ups"]
    assert len(follow_ups) == 2
    titles = {f["task_title"] for f in follow_ups}
    assert titles == {
        "Ta ned tørt tøy, brette og legge i skap",
        "Tømme lofilter og vannbeholder på trommel",
    }

    # Both should be SCHEDULED (delay=150 min) -> visible in scheduled_waiting
    res_waiting = client.get(
        f"/api/tasks/instances?space_id={sample_space.id}&view=scheduled_waiting",
        headers=auth_headers,
    )
    assert res_waiting.status_code == 200
    assert len(res_waiting.get_json()) == 2

    # Trigger another task, snooze it, then skip it via HTTP
    sorter_def = next(d for d in defs if d["title"] == "Sortere skittentøy etter farge og tekstil")
    res_trig2 = client.post(
        f"/api/tasks/definitions/{sorter_def['id']}/trigger?space_id={sample_space.id}",
        headers=auth_headers,
        json={},
    )
    inst2_id = res_trig2.get_json()["id"]

    res_snooze = client.post(
        f"/api/tasks/instances/{inst2_id}/snooze?space_id={sample_space.id}",
        headers=auth_headers,
        json={"snooze_minutes": 180},
    )
    assert res_snooze.status_code == 200
    assert res_snooze.get_json()["status"] == "SNOOZED"

    res_skip = client.post(
        f"/api/tasks/instances/{inst2_id}/skip?space_id={sample_space.id}",
        headers=auth_headers,
        json={"reason": "Lite tøy i kurven"},
    )
    assert res_skip.status_code == 200
    assert res_skip.get_json()["points_earned"] == 0
    assert res_skip.get_json()["instance"]["status"] == "SKIPPED"
    assert res_skip.get_json()["next_recurrence_instance"] is not None

    # Verify audit events emitted for task mutations
    event_types = set(
        db_session.execute(select(Event.event_type).where(Event.space_id == sample_space.id)).scalars().all()
    )
    assert {
        "TASK_DEFINITION_UPDATED",
        "TASK_INSTANCE_CREATED",
        "TASK_INSTANCE_COMPLETED",
        "TASK_INSTANCE_SNOOZED",
        "TASK_INSTANCE_SKIPPED",
    }.issubset(event_types)


def test_task_events_enriched_and_filterable_by_container_and_asset(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict,
):
    """Verify enriched task events match both item_id (asset_id) and container_id filters on /events."""
    room = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Vaskerom",
        container_type="LOCATION",
    )
    db_session.add(room)
    db_session.flush()

    asset = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=room.id,
        name="Varmepumpe Stue",
        quantity=1,
        unit="pcs",
        status="IN_USE",
    )
    db_session.add(asset)
    db_session.commit()

    res_def = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Rense varmepumpefilter",
            "container_id": str(room.id),
            "asset_id": str(asset.id),
            "estimated_minutes": 10,
            "create_immediate_instance": True,
        },
    )
    assert res_def.status_code == 201
    def_data = res_def.get_json()
    inst_id = def_data["immediate_instance"]["id"]

    res_comp = client.post(
        f"/api/spaces/{sample_space.id}/tasks/instances/{inst_id}/complete",
        headers=auth_headers,
        json={"actual_minutes": 9},
    )
    assert res_comp.status_code == 200

    res_asset_events = client.get(
        f"/api/spaces/{sample_space.id}/events?item_id={asset.id}&enrich=true",
        headers=auth_headers,
    )
    assert res_asset_events.status_code == 200
    asset_events = res_asset_events.get_json()["events"]
    asset_event_types = {e["event_type"] for e in asset_events}
    assert {"TASK_DEFINITION_CREATED", "TASK_INSTANCE_CREATED", "TASK_INSTANCE_COMPLETED"}.issubset(
        asset_event_types
    )
    completed_ev = next(e for e in asset_events if e["event_type"] == "TASK_INSTANCE_COMPLETED")
    assert completed_ev["payload"]["title"] == "Rense varmepumpefilter"
    assert completed_ev["payload"]["asset_name"] == "Varmepumpe Stue"
    assert completed_ev["payload"]["container_name"] == "Vaskerom"

    res_container_events = client.get(
        f"/api/spaces/{sample_space.id}/events?container_id={room.id}&enrich=true",
        headers=auth_headers,
    )
    assert res_container_events.status_code == 200
    container_event_types = {e["event_type"] for e in res_container_events.get_json()["events"]}
    assert {"TASK_DEFINITION_CREATED", "TASK_INSTANCE_CREATED", "TASK_INSTANCE_COMPLETED"}.issubset(
        container_event_types
    )

