from __future__ import annotations

import os
import threading
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

import app.database
from app.models import MemberProfile, RewardLedger, Role, Space, SpaceMembership, TaskDefinition, TaskInstance, User
from app.schemas.memberships import SpaceMembershipGrantInput, SpaceMembershipRevokeInput
from app.services.identity_service import ensure_identity_records_for_user
from app.services.membership_service import (
    MembershipConflictError,
    grant_space_membership,
    revoke_space_membership,
)
from app.services.quest_service import claim_quest
from app.services.tasks import TaskValidationError, complete_task_instance, get_profile_reward_balance, redeem_rewards

pytestmark = pytest.mark.skipif(
    not (os.getenv("TEST_DATABASE_URL") or "").startswith(("postgresql", "postgres")),
    reason="Multi-connection concurrency tests require PostgreSQL (executed in PG 16 CI)",
)


def _new_session():
    return sessionmaker(autocommit=False, autoflush=False, bind=app.database.engine)()


def test_pg_concurrent_task_completion_awards_points_once(db_session, sample_space: Space, sample_user: User):
    _, _, prof = ensure_identity_records_for_user(db_session, sample_user, display_name="Owner")
    td = TaskDefinition(id=uuid.uuid4(), space_id=sample_space.id, title="Concurrent Chore", base_points=30)
    db_session.add(td)
    db_session.flush()
    inst = TaskInstance(id=uuid.uuid4(), space_id=sample_space.id, task_def_id=td.id, status="OPEN")
    db_session.add(inst)
    db_session.commit()

    barrier = threading.Barrier(4)
    results: list[str] = []
    lock = threading.Lock()

    def worker():
        s = _new_session()
        try:
            barrier.wait()
            complete_task_instance(
                session=s,
                space_id=sample_space.id,
                instance_id=inst.id,
                beneficiary_profile_id=prof.id,
                actor_id=sample_user.id,
            )
            s.commit()
            with lock:
                results.append("ok")
        except TaskValidationError:
            s.rollback()
            with lock:
                results.append("conflict")
        finally:
            s.close()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("ok") == 1
    assert results.count("conflict") == 3
    assert get_profile_reward_balance(db_session, sample_space.id, prof.id) == 30


def test_pg_concurrent_reward_redemption_prevents_negative_balance(
    db_session, sample_space: Space, sample_user: User
):
    _, _, prof = ensure_identity_records_for_user(db_session, sample_user, display_name="Owner")
    seed = RewardLedger(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        member_id=sample_user.id,
        member_profile_id=prof.id,
        points_delta=50,
        reason_code="MANUAL_ADJUSTMENT",
        reason="Seed",
    )
    db_session.add(seed)
    db_session.commit()

    barrier = threading.Barrier(4)
    results: list[str] = []
    lock = threading.Lock()

    def worker():
        s = _new_session()
        try:
            barrier.wait()
            redeem_rewards(
                session=s,
                space_id=sample_space.id,
                actor_id=sample_user.id,
                member_profile_id=prof.id,
                actor_role_name="OWNER",
                points=30,
                reason="Concurrent Coffee",
            )
            s.commit()
            with lock:
                results.append("ok")
        except TaskValidationError:
            s.rollback()
            with lock:
                results.append("insufficient")
        finally:
            s.close()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("ok") == 1
    assert results.count("insufficient") == 3
    assert get_profile_reward_balance(db_session, sample_space.id, prof.id) == 20


def test_pg_concurrent_last_owner_revocation_preserves_one_owner(
    db_session, sample_space: Space, sample_user: User
):
    """PPL-044: Two OWNERs simultaneously revoking each other must leave exactly one active OWNER."""
    _, owner_a_mem, _ = ensure_identity_records_for_user(db_session, sample_user, display_name="Owner A")
    owner_b_mem = grant_space_membership(
        session=db_session,
        space_id=sample_space.id,
        actor_id=owner_a_mem.id,
        payload=SpaceMembershipGrantInput(
            subject_id="sub-concurrent-owner-b",
            role_name="OWNER",
            display_name="Owner B",
        ),
    )
    db_session.commit()

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def worker(actor_id: uuid.UUID, target_membership_id: uuid.UUID):
        s = _new_session()
        try:
            barrier.wait()
            revoke_space_membership(
                session=s,
                space_id=sample_space.id,
                actor_id=actor_id,
                membership_id=target_membership_id,
                payload=SpaceMembershipRevokeInput(profile_outcome="ARCHIVED"),
            )
            s.commit()
            with lock:
                results.append("ok")
        except MembershipConflictError:
            s.rollback()
            with lock:
                results.append("conflict")
        finally:
            s.close()

    t1 = threading.Thread(target=worker, args=(owner_a_mem.id, owner_b_mem.id))
    t2 = threading.Thread(target=worker, args=(owner_b_mem.id, owner_a_mem.id))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert results.count("ok") == 1
    assert results.count("conflict") == 1

    db_session.expire_all()
    owner_role = db_session.execute(
        select(Role).where(Role.space_id == sample_space.id, Role.name == "OWNER")
    ).scalar_one()
    active_owners = db_session.execute(
        select(SpaceMembership).where(
            SpaceMembership.space_id == sample_space.id,
            SpaceMembership.role_id == owner_role.id,
            SpaceMembership.status == "ACTIVE",
        )
    ).scalars().all()
    assert len(active_owners) == 1
