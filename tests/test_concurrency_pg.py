from __future__ import annotations

import os
import threading
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

import app.database
from app.models import MemberProfile, RewardLedger, Role, Space, SpaceMembership, TaskDefinition, TaskInstance
from app.schemas.memberships import SpaceMembershipGrantInput, SpaceMembershipRevokeInput
from app.services.identity_service import get_linked_profile_id_for_membership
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


def _ensure_member_role(session, space_id: uuid.UUID) -> Role:
    existing = session.execute(
        select(Role).where(Role.space_id == space_id, Role.name == "MEMBER")
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    role = Role(id=uuid.uuid4(), space_id=space_id, name="MEMBER")
    session.add(role)
    session.flush()
    return role


def test_pg_concurrent_task_completion_awards_points_once(db_session, sample_space: Space, sample_user: SpaceMembership):
    prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    assert prof_id is not None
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
                beneficiary_profile_id=prof_id,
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
    assert get_profile_reward_balance(db_session, sample_space.id, prof_id) == 30


def test_pg_concurrent_reward_redemption_prevents_negative_balance(
    db_session, sample_space: Space, sample_user: SpaceMembership
):
    prof_id = get_linked_profile_id_for_membership(db_session, sample_space.id, sample_user.id)
    assert prof_id is not None
    seed = RewardLedger(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        member_profile_id=prof_id,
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
                member_profile_id=prof_id,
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
    assert get_profile_reward_balance(db_session, sample_space.id, prof_id) == 20


def test_pg_concurrent_last_owner_revocation_preserves_one_owner(
    db_session, sample_space: Space, sample_user: SpaceMembership
):
    """PPL-044: Two OWNERs simultaneously revoking each other must leave exactly one active OWNER."""
    _ensure_member_role(db_session, sample_space.id)
    owner_a_mem = sample_user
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



def test_pg_concurrent_delete_account_vs_role_demotion_preserves_owner(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """
    RISK-001 / BUG-006: Two active OWNERs simultaneously race `delete_user_account` vs
    `change_membership_role(MEMBER)`. Deterministic `UserAccount -> Space` locking guarantees
    at least 1 effective active OWNER survives.
    """
    from app.core.authorization import count_effective_active_owners
    from app.schemas.memberships import SpaceMembershipGrantInput, SpaceMembershipRoleUpdateInput
    from app.services.membership_service import (
        MembershipConflictError,
        change_membership_role,
        grant_space_membership,
    )
    from app.services.privacy_service import AccountDeletionConflictError, delete_user_account

    _ensure_member_role(db_session, sample_space.id)
    owner_a_mem = sample_user
    owner_b_mem = grant_space_membership(
        session=db_session,
        space_id=sample_space.id,
        actor_id=owner_a_mem.id,
        payload=SpaceMembershipGrantInput(
            subject_id="sub-concurrent-del-owner-b",
            role_name="OWNER",
            display_name="Owner B",
        ),
    )
    owner_b_acct_id = owner_b_mem.user_account_id
    db_session.commit()

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def worker_delete():
        s = _new_session()
        try:
            barrier.wait()
            delete_user_account(s, owner_b_acct_id, erase_linked_profiles=True)
            s.commit()
            with lock:
                results.append("deleted")
        except AccountDeletionConflictError:
            s.rollback()
            with lock:
                results.append("conflict")
        finally:
            s.close()

    def worker_demote():
        s = _new_session()
        try:
            barrier.wait()
            change_membership_role(
                session=s,
                space_id=sample_space.id,
                actor_id=owner_b_mem.id,
                membership_id=owner_a_mem.id,
                payload=SpaceMembershipRoleUpdateInput(role_name="MEMBER"),
            )
            s.commit()
            with lock:
                results.append("demoted")
        except MembershipConflictError:
            s.rollback()
            with lock:
                results.append("conflict")
        finally:
            s.close()

    t1 = threading.Thread(target=worker_delete)
    t2 = threading.Thread(target=worker_demote)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert results.count("conflict") == 1
    db_session.expire_all()
    assert count_effective_active_owners(db_session, sample_space.id) == 1


def test_pg_concurrent_profile_link_races_serialize_cleanly(
    db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """
    RISK-001 / BUG-004: Two concurrent `link_member_profile` calls attempting to link two different
    passive profiles to the same unlinked `SpaceMembership` serialize cleanly (1 succeeds, 1 raises 409).
    """
    from app.schemas.memberships import SpaceMembershipGrantInput
    from app.schemas.people import MemberProfileCreateInput
    from app.services.membership_service import grant_space_membership
    from app.services.people_service import (
        PeopleConflictError,
        create_member_profile,
        link_member_profile,
        unlink_member_profile,
    )

    _ensure_member_role(db_session, sample_space.id)
    p1 = create_member_profile(
        db_session,
        sample_space.id,
        sample_user.id,
        "OWNER",
        MemberProfileCreateInput(display_name="Passive 1", profile_kind="RESIDENT"),
    )
    p2 = create_member_profile(
        db_session,
        sample_space.id,
        sample_user.id,
        "OWNER",
        MemberProfileCreateInput(display_name="Passive 2", profile_kind="RESIDENT"),
    )
    mem = grant_space_membership(
        db_session,
        sample_space.id,
        sample_user.id,
        SpaceMembershipGrantInput(subject_id="sub-link-race", role_name="MEMBER", display_name="Temp"),
    )
    # Clear original_profile_id to simulate a fresh unlinked membership racing on two passive profiles
    orig_prof = db_session.execute(
        select(MemberProfile).where(MemberProfile.membership_id == mem.id)
    ).scalar_one()
    unlink_member_profile(db_session, sample_space.id, sample_user.id, orig_prof.id)
    mem.original_profile_id = None
    db_session.commit()

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def worker(pid: uuid.UUID):
        s = _new_session()
        try:
            barrier.wait()
            link_member_profile(s, sample_space.id, sample_user.id, pid, mem.id)
            s.commit()
            with lock:
                results.append("ok")
        except PeopleConflictError:
            s.rollback()
            with lock:
                results.append("conflict")
        finally:
            s.close()

    t1 = threading.Thread(target=worker, args=(p1.id,))
    t2 = threading.Thread(target=worker, args=(p2.id,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert results.count("ok") == 1
    assert results.count("conflict") == 1



def test_pg_concurrent_task_complete_vs_snooze_never_resurrects(
    db_session, sample_space: Space, sample_user: SpaceMembership
):
    """
    RISK-001 (P0): Concurrent `complete_task_instance` vs `snooze_task_instance` must never
    overwrite `DONE` back to `SNOOZED` or allow a second reward issuance.
    """
    from app.services.tasks import snooze_task_instance

    td = TaskDefinition(id=uuid.uuid4(), space_id=sample_space.id, title="Race Task", base_points=25)
    db_session.add(td)
    db_session.flush()
    inst = TaskInstance(id=uuid.uuid4(), space_id=sample_space.id, task_def_id=td.id, status="OPEN")
    db_session.add(inst)
    db_session.commit()

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def worker_complete():
        s = _new_session()
        try:
            barrier.wait()
            complete_task_instance(s, sample_space.id, inst.id, actor_id=sample_user.id)
            s.commit()
            with lock:
                results.append("completed")
        except TaskValidationError:
            s.rollback()
            with lock:
                results.append("complete_rejected")
        finally:
            s.close()

    def worker_snooze():
        s = _new_session()
        try:
            barrier.wait()
            snooze_task_instance(s, sample_space.id, inst.id, actor_id=sample_user.id, snooze_minutes=60)
            s.commit()
            with lock:
                results.append("snoozed")
        except TaskValidationError:
            s.rollback()
            with lock:
                results.append("snooze_rejected")
        finally:
            s.close()

    t1 = threading.Thread(target=worker_complete)
    t2 = threading.Thread(target=worker_snooze)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    db_session.expire_all()
    final_inst = db_session.get(TaskInstance, inst.id)
    assert final_inst.status == "DONE"
    ledger_rows = db_session.execute(
        select(RewardLedger).where(RewardLedger.space_id == sample_space.id, RewardLedger.instance_id == inst.id)
    ).scalars().all()
    assert len(ledger_rows) == 1


def test_pg_concurrent_food_consumption_prevents_lost_updates(
    db_session, sample_space: Space, sample_user: SpaceMembership
):
    """
    BUG-007: Two independent PG connections concurrently consume 6.00 from a 10.00 FOOD lot.
    Row locking guarantees final quantity == 0.00 and total deducted across both calls == 10.00.
    """
    from decimal import Decimal
    from app.models.inventory import Container, Item
    from app.schemas.food import FoodConsumeRequest
    from app.services.food_service import FoodValidationError, consume_food

    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Fridge", container_type="LOCATION")
    db_session.add(c)
    db_session.flush()
    milk = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=c.id,
        name="Milk",
        domain="FOOD",
        quantity=Decimal("10.00"),
        unit="l",
        status="AVAILABLE",
    )
    db_session.add(milk)
    db_session.commit()

    barrier = threading.Barrier(2)
    deducted_totals: list[Decimal] = []
    lock = threading.Lock()

    def worker():
        s = _new_session()
        try:
            barrier.wait()
            res = consume_food(
                s,
                sample_space.id,
                sample_user.id,
                FoodConsumeRequest(item_id=milk.id, quantity=Decimal("6.00"), unit="l"),
                trigger_restock=False,
            )
            s.commit()
            with lock:
                deducted_totals.extend(ch.deducted_quantity for ch in res.lots_updated)
        except FoodValidationError:
            s.rollback()
        finally:
            s.close()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    db_session.expire_all()
    refreshed = db_session.get(Item, milk.id)
    assert refreshed.quantity == Decimal("0.00")
    assert sum(deducted_totals) == Decimal("10.00")


def test_pg_concurrent_procurement_receipt_creates_single_stock_lot(
    db_session, sample_space: Space, sample_user: SpaceMembership
):
    """
    BUG-008: Two concurrent `receive_procurement_item` calls on the same ProcurementItem
    must serialize so exactly 1 succeeds and exactly 1 Item lot is created.
    """
    from decimal import Decimal
    from app.models.inventory import Container, Item
    from app.models.procurement import ProcurementItem
    from app.schemas.procurement import ReceiveProcurementItemRequest
    from app.services.procurement_service import ProcurementValidationError, receive_procurement_item

    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Pantry", container_type="LOCATION")
    db_session.add(c)
    db_session.flush()
    p = ProcurementItem(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Rice",
        domain="FOOD",
        quantity=Decimal("2.00"),
        unit="kg",
        status="PURCHASED",
        preferred_container_id=c.id,
        created_by=sample_user.id,
    )
    db_session.add(p)
    db_session.commit()

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def worker():
        s = _new_session()
        try:
            barrier.wait()
            receive_procurement_item(
                s,
                sample_space.id,
                sample_user.id,
                p.id,
                ReceiveProcurementItemRequest(container_id=c.id),
            )
            s.commit()
            with lock:
                results.append("ok")
        except ProcurementValidationError:
            s.rollback()
            with lock:
                results.append("rejected")
        finally:
            s.close()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert results.count("ok") == 1
    assert results.count("rejected") == 1
    db_session.expire_all()
    items = db_session.execute(select(Item).where(Item.space_id == sample_space.id, Item.name == "Rice")).scalars().all()
    assert len(items) == 1
    assert items[0].quantity == Decimal("2.00")
