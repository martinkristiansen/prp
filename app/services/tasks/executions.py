from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.module_registry import is_module_enabled, module_for_item_domain
from app.models.identity import MemberProfile, User
from app.models.inventory import Item
from app.models.tasks import RewardLedger, TaskDefinition, TaskInstance
from app.schemas.food import FoodConsumeRequest
from app.schemas.tasks import KCSCompletionUpdates
from app.services.event_service import emit_event
from app.services.tasks.chaining import _spawn_next_recurrence_if_needed
from app.services.tasks.common import (
    TaskNotFoundError,
    TaskPermissionError,
    TaskValidationError,
    _task_def_event_context,
    _validate_space_foreign_keys,
    ensure_utc,
    resolve_assignee_for_definition,
    resolve_assignee_profile_for_definition,
    validate_active_profile,
)
from app.services.tasks.knowledge import _apply_kcs_updates
from app.services.unit_service import convert_quantity, normalize_unit_key


def create_task_instance(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    task_def: TaskDefinition,
    assigned_to: uuid.UUID | None = None,
    use_default_assignment: bool = True,
    status: str = "OPEN",
    available_at: datetime | None = None,
    due_at: datetime | None = None,
    parent_instance_id: uuid.UUID | None = None,
    chain_root_id: uuid.UUID | None = None,
    assigned_profile_id: uuid.UUID | None = None,
) -> TaskInstance:
    now_utc = datetime.now(timezone.utc)
    avail = ensure_utc(available_at) or now_utc
    from app.services.identity_service import get_linked_profile_id_for_membership

    if assigned_profile_id is not None:
        prof = validate_active_profile(session, space_id, assigned_profile_id)
        resolved_assignee = prof.membership_id
        resolved_profile_id: uuid.UUID | None = prof.id
    elif assigned_to is not None:
        _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=assigned_to)
        resolved_assignee = assigned_to
        resolved_profile_id = get_linked_profile_id_for_membership(session, space_id, assigned_to)
    elif use_default_assignment:
        resolved_assignee, resolved_profile_id = resolve_assignee_profile_for_definition(
            session, space_id, task_def
        )
    else:
        resolved_assignee = None
        resolved_profile_id = None

    instance = TaskInstance(
        id=uuid.uuid4(),
        space_id=space_id,
        task_def_id=task_def.id,
        assigned_to=resolved_assignee,
        assigned_profile_id=resolved_profile_id,
        status=status,
        parent_instance_id=parent_instance_id,
        chain_root_id=chain_root_id,
        available_at=avail,
        due_at=ensure_utc(due_at),
    )
    session.add(instance)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_INSTANCE_CREATED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(task_def.id),
            **_task_def_event_context(task_def),
            "status": instance.status,
            "assigned_to": str(instance.assigned_to) if instance.assigned_to else None,
            "parent_instance_id": str(parent_instance_id) if parent_instance_id else None,
            "chain_root_id": str(chain_root_id) if chain_root_id else None,
        },
    )
    return instance


def _deduct_consumable_resources(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    instance: TaskInstance,
    task_def: TaskDefinition,
) -> list[dict[str, Any]]:
    from app.services.food_service import (
        FoodValidationError,
        compute_aggregate_ingredient_stock,
        consume_food,
    )
    from app.services.procurement_service import maybe_create_restock_suggestion

    deductions: list[dict[str, Any]] = []
    for req in task_def.resource_requirements:
        if not req.is_consumable:
            continue

        needed = Decimal(str(req.quantity_needed if req.quantity_needed is not None else 0)).quantize(
            Decimal("0.01")
        )

        # Generic template_id / ingredient_key FEFO deduction (EPIC 4)
        # OD-22: skip automated food deduction when `food` module is disabled
        if req.resource_id is None and (req.template_id is not None or req.ingredient_key):
            if needed <= Decimal("0.00") or not is_module_enabled(session, space_id, "food"):
                continue
            _agg, _mixed, matched = compute_aggregate_ingredient_stock(
                session=session,
                space_id=space_id,
                target_unit=req.unit or "pcs",
                template_id=req.template_id,
                ingredient_key=req.ingredient_key,
            )
            if not matched:
                continue
            try:
                res = consume_food(
                    session=session,
                    space_id=space_id,
                    actor_id=actor_id,
                    payload=FoodConsumeRequest(
                        template_id=req.template_id,
                        ingredient_key=req.ingredient_key,
                        quantity=needed,
                        unit=req.unit,
                    ),
                    trigger_restock=True,
                    task_instance_id=instance.id,
                    task_def_id=task_def.id,
                )
                for ch in res.lots_updated:
                    deductions.append(
                        {
                            "item_id": str(ch.item_id),
                            "item_name": ch.item_name,
                            "deducted": str(ch.deducted_quantity),
                            "new_quantity": str(ch.remaining_quantity),
                            "status": ch.status,
                        }
                    )
            except FoodValidationError:
                continue
            continue

        if req.resource_id is None:
            continue

        item = session.execute(
            select(Item).where(Item.id == req.resource_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if not item:
            continue
        # OD-22: skip automated stock deduction if target domain's module is disabled
        if not is_module_enabled(session, space_id, module_for_item_domain(item.domain)):
            continue

        deduct_in_item_unit = needed
        if req.unit and normalize_unit_key(req.unit) != normalize_unit_key(item.unit):
            converted = convert_quantity(needed, req.unit, item.unit)
            if converted is not None:
                deduct_in_item_unit = converted

        old_qty = Decimal(str(item.quantity if item.quantity is not None else 0))
        new_qty = max(Decimal("0.00"), (old_qty - deduct_in_item_unit).quantize(Decimal("0.01")))
        old_status = item.status
        item.quantity = new_qty
        if new_qty == Decimal("0.00") and item.status in ("AVAILABLE", "IN_USE"):
            item.status = "CONSUMED"
        session.flush()

        updates_payload: dict[str, Any] = {"quantity": str(new_qty)}
        if item.status != old_status:
            updates_payload["status"] = item.status

        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="ITEM_UPDATED",
            payload={
                "item_id": str(item.id),
                "updates": updates_payload,
                "reason": "task_consumable_deduction",
                "task_instance_id": str(instance.id),
                "task_def_id": str(task_def.id),
            },
        )
        maybe_create_restock_suggestion(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            item=item,
            source="TASK_RESTOCK",
            source_task_instance_id=instance.id,
        )
        deductions.append(
            {
                "item_id": str(item.id),
                "item_name": item.name,
                "deducted": str(deduct_in_item_unit),
                "new_quantity": str(new_qty),
                "status": item.status,
            }
        )
    return deductions


def complete_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    member_id: uuid.UUID | None = None,
    actual_minutes: int | None = None,
    kcs_updates: KCSCompletionUpdates | dict[str, Any] | None = None,
    triggered_optional_rules: list[uuid.UUID] | None = None,
    completion_notes: str | None = None,
    now: datetime | None = None,
    actor_id: uuid.UUID | None = None,
    beneficiary_profile_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """
    Atomically completes a TaskInstance:
    - Marks status DONE, sets completed_at, actual_minutes, completion_notes
    - Applies inline KCS updates to TaskDefinition
    - Deducts consumable TaskResourceRequirement quantities (respecting OD-22 enabled modules)
    - Awards base_points (+20% bonus for chained follow-up completed within due_at) in RewardLedger
      attributed to `beneficiary_profile_id` (passive or linked!) while keeping `Event.actor_id == caller`
    - Generates next RecurrenceRule instance if active
    - Spawns TaskFollowUpRule chained instances (mandatory + selected optional)
    - Emits TASK_INSTANCE_COMPLETED event
    """
    instance = session.execute(
        select(TaskInstance)
        .options(
            selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.recurrence_rule),
            selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.resource_requirements),
            selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.follow_up_rules),
        )
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"TaskInstance '{instance_id}' is already closed with status '{instance.status}'")

    from app.services.identity_service import get_linked_profile_id_for_membership

    effective_actor_id = actor_id or member_id
    if effective_actor_id is None:
        raise TaskValidationError("An authenticated actor_id or member_id is required to complete a task")
    _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=effective_actor_id)

    target_profile_id: uuid.UUID | None = None
    target_member_id: uuid.UUID | None = None
    if beneficiary_profile_id is not None:
        prof = validate_active_profile(session, space_id, beneficiary_profile_id)
        target_profile_id = prof.id
        target_member_id = prof.membership_id
    elif member_id is not None:
        _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=member_id)
        target_member_id = member_id
        target_profile_id = get_linked_profile_id_for_membership(session, space_id, member_id)
    else:
        target_member_id = effective_actor_id
        target_profile_id = get_linked_profile_id_for_membership(session, space_id, effective_actor_id)

    completed_at = ensure_utc(now) or datetime.now(timezone.utc)
    if actual_minutes is not None and actual_minutes < 1:
        raise TaskValidationError("actual_minutes must be >= 1")

    # Atomic conditional state transition prevents duplicate completion / double reward issuance under concurrency
    claim_values: dict[str, Any] = {
        "status": "DONE",
        "completed_at": completed_at,
        "assigned_to": target_member_id,
        "assigned_profile_id": target_profile_id,
    }
    if actual_minutes is not None:
        claim_values["actual_minutes"] = actual_minutes
    if completion_notes is not None:
        claim_values["completion_notes"] = completion_notes

    claim_res = session.execute(
        update(TaskInstance)
        .where(
            TaskInstance.id == instance_id,
            TaskInstance.space_id == space_id,
            TaskInstance.status.notin_(("DONE", "SKIPPED")),
        )
        .values(**claim_values)
    )
    if claim_res.rowcount != 1:
        raise TaskValidationError(
            f"TaskInstance '{instance_id}' is already closed or was completed concurrently"
        )
    session.refresh(instance)

    task_def = instance.task_definition
    kcs_applied = _apply_kcs_updates(task_def, actual_minutes, kcs_updates)
    deducted_resources = _deduct_consumable_resources(session, space_id, effective_actor_id, instance, task_def)

    # Calculate points (+20% chain deadline bonus when parent_instance_id set and completed <= due_at)
    points_earned = int(task_def.base_points)
    bonus_applied = False
    due_utc = ensure_utc(instance.due_at)
    if instance.parent_instance_id is not None and due_utc is not None and completed_at <= due_utc:
        points_earned = int(round(points_earned * 1.20))
        bonus_applied = True

    reason = f"Fullført: {task_def.title}" + (" (+20% kjede-tidsfristbonus)" if bonus_applied else "")
    ledger_entry = RewardLedger(
        id=uuid.uuid4(),
        space_id=space_id,
        member_id=target_member_id,
        member_profile_id=target_profile_id,
        instance_id=instance.id,
        points_delta=points_earned,
        reason_code="TASK_COMPLETED",
        reason=reason[:255],
    )
    session.add(ledger_entry)
    session.flush()

    next_recurrence = _spawn_next_recurrence_if_needed(
        session=session,
        space_id=space_id,
        actor_id=effective_actor_id,
        task_def=task_def,
        completed_at=completed_at,
        previous_due_at=instance.due_at,
    )

    optional_set = {uuid.UUID(str(rid)) for rid in (triggered_optional_rules or [])}
    spawned_follow_ups: list[TaskInstance] = []
    sorted_rules = sorted(task_def.follow_up_rules, key=lambda r: (r.sort_order, str(r.id)))

    for rule in sorted_rules:
        if rule.trigger_status != "DONE":
            continue
        if rule.is_optional and rule.id not in optional_set:
            continue

        target_def = session.execute(
            select(TaskDefinition).where(
                TaskDefinition.id == rule.target_task_def_id,
                TaskDefinition.space_id == space_id,
            )
        ).scalar_one_or_none()
        if not target_def:
            continue

        avail_at = completed_at + timedelta(minutes=rule.delay_minutes)
        child_status = "SCHEDULED" if rule.delay_minutes > 0 else "OPEN"
        child_due_at = (
            avail_at + timedelta(minutes=rule.due_window_minutes)
            if rule.due_window_minutes is not None
            else None
        )

        if rule.assignment_mode == "INHERIT_PREVIOUS":
            child_assignee = member_id
            use_target_default = False
        elif rule.assignment_mode == "BOUNTY_POOL":
            child_assignee = None
            use_target_default = False
        else:
            child_assignee = None
            use_target_default = True

        child_inst = create_task_instance(
            session=session,
            space_id=space_id,
            actor_id=effective_actor_id,
            task_def=target_def,
            assigned_to=child_assignee,
            use_default_assignment=use_target_default,
            status=child_status,
            available_at=avail_at,
            due_at=child_due_at,
            parent_instance_id=instance.id,
            chain_root_id=instance.chain_root_id or instance.id,
        )
        spawned_follow_ups.append(child_inst)

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=effective_actor_id,
        event_type="TASK_INSTANCE_COMPLETED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(task_def.id),
            "beneficiary_member_id": str(target_member_id) if target_member_id else None,
            "beneficiary_profile_id": str(target_profile_id) if target_profile_id else None,
            **_task_def_event_context(task_def),
            "actual_minutes": actual_minutes,
            "points_earned": points_earned,
            "bonus_applied": bonus_applied,
            "kcs_applied": kcs_applied,
            "deducted_resources": deducted_resources,
            "next_recurrence_instance_id": str(next_recurrence.id) if next_recurrence else None,
            "spawned_follow_up_ids": [str(f.id) for f in spawned_follow_ups],
        },
    )
    session.flush()

    return {
        "instance": instance,
        "points_earned": points_earned,
        "bonus_applied": bonus_applied,
        "ledger_entry": ledger_entry,
        "next_recurrence_instance": next_recurrence,
        "spawned_follow_ups": spawned_follow_ups,
        "deducted_resources": deducted_resources,
    }


def snooze_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    actor_id: uuid.UUID,
    new_due_at: datetime | None = None,
    snooze_minutes: int | None = None,
    now: datetime | None = None,
) -> TaskInstance:
    instance = session.execute(
        select(TaskInstance)
        .options(selectinload(TaskInstance.task_definition))
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"Cannot snooze closed TaskInstance '{instance_id}' with status '{instance.status}'")

    now_utc = ensure_utc(now) or datetime.now(timezone.utc)
    if new_due_at is not None:
        target_due = ensure_utc(new_due_at)
    elif snooze_minutes is not None:
        if snooze_minutes < 1:
            raise TaskValidationError("snooze_minutes must be >= 1")
        base_dt = ensure_utc(instance.due_at) or now_utc
        target_due = base_dt + timedelta(minutes=snooze_minutes)
    else:
        target_due = now_utc + timedelta(hours=24)

    instance.due_at = target_due
    instance.status = "SNOOZED"
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_INSTANCE_SNOOZED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(instance.task_def_id),
            **_task_def_event_context(instance.task_definition),
            "due_at": target_due.isoformat() if target_due else None,
        },
    )
    return instance


def skip_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    actor_id: uuid.UUID,
    reason: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Marks instance SKIPPED with 0 points, spawns next ordinary recurrence if configured,
    and explicitly BREAKS all outgoing TaskFollowUpRule chains.
    """
    instance = session.execute(
        select(TaskInstance)
        .options(selectinload(TaskInstance.task_definition).selectinload(TaskDefinition.recurrence_rule))
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"TaskInstance '{instance_id}' is already closed with status '{instance.status}'")

    now_utc = ensure_utc(now) or datetime.now(timezone.utc)
    skip_values: dict[str, Any] = {
        "status": "SKIPPED",
        "completed_at": now_utc,
    }
    if reason is not None:
        skip_values["completion_notes"] = reason

    skip_res = session.execute(
        update(TaskInstance)
        .where(
            TaskInstance.id == instance_id,
            TaskInstance.space_id == space_id,
            TaskInstance.status.notin_(("DONE", "SKIPPED")),
        )
        .values(**skip_values)
    )
    if skip_res.rowcount != 1:
        raise TaskValidationError(
            f"TaskInstance '{instance_id}' is already closed or was skipped concurrently"
        )
    session.refresh(instance)

    next_recurrence = _spawn_next_recurrence_if_needed(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        task_def=instance.task_definition,
        completed_at=now_utc,
        previous_due_at=instance.due_at,
    )

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="TASK_INSTANCE_SKIPPED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(instance.task_def_id),
            **_task_def_event_context(instance.task_definition),
            "reason": reason,
            "points_earned": 0,
            "chain_broken": True,
            "next_recurrence_instance_id": str(next_recurrence.id) if next_recurrence else None,
        },
    )
    session.flush()
    return {
        "instance": instance,
        "points_earned": 0,
        "next_recurrence_instance": next_recurrence,
    }


def claim_task_instance(
    session: Session,
    space_id: uuid.UUID,
    instance_id: uuid.UUID,
    member_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    profile_id: uuid.UUID | None = None,
) -> TaskInstance:
    instance = session.execute(
        select(TaskInstance)
        .options(selectinload(TaskInstance.task_definition))
        .where(TaskInstance.id == instance_id, TaskInstance.space_id == space_id)
    ).scalar_one_or_none()
    if not instance:
        raise TaskNotFoundError(f"TaskInstance '{instance_id}' not found in space '{space_id}'")

    if instance.status in ("DONE", "SKIPPED"):
        raise TaskValidationError(f"Cannot claim closed TaskInstance '{instance_id}'")

    from app.services.identity_service import get_linked_profile_id_for_membership

    effective_actor_id = actor_id or member_id
    if effective_actor_id is None:
        raise TaskValidationError("actor_id is required to claim a task")

    if profile_id is not None:
        prof = validate_active_profile(session, space_id, profile_id)
        instance.assigned_profile_id = prof.id
        instance.assigned_to = prof.membership_id
    else:
        target_uid = member_id or effective_actor_id
        _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=target_uid)
        instance.assigned_to = target_uid
        instance.assigned_profile_id = get_linked_profile_id_for_membership(session, space_id, target_uid)

    if instance.status == "SNOOZED":
        instance.status = "OPEN"
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=effective_actor_id,
        event_type="TASK_INSTANCE_CLAIMED",
        payload={
            "instance_id": str(instance.id),
            "task_def_id": str(instance.task_def_id),
            **_task_def_event_context(instance.task_definition),
            "assigned_to": str(instance.assigned_to) if instance.assigned_to else None,
            "assigned_profile_id": str(instance.assigned_profile_id) if instance.assigned_profile_id else None,
        },
    )
    return instance


def get_member_reward_balance(session: Session, space_id: uuid.UUID, member_id: uuid.UUID) -> int:
    total = session.execute(
        select(func.coalesce(func.sum(RewardLedger.points_delta), 0)).where(
            RewardLedger.space_id == space_id,
            RewardLedger.member_id == member_id,
        )
    ).scalar_one()
    return int(total or 0)


def get_profile_reward_balance(session: Session, space_id: uuid.UUID, profile_id: uuid.UUID) -> int:
    """Computes total reward balance for a `MemberProfile` (linked or passive)."""
    prof = session.execute(
        select(MemberProfile).where(
            MemberProfile.id == profile_id,
            MemberProfile.space_id == space_id,
        )
    ).scalar_one_or_none()
    if prof is None:
        return 0
    if prof.membership_id is not None:
        cond = or_(
            RewardLedger.member_profile_id == prof.id,
            (RewardLedger.member_profile_id.is_(None)) & (RewardLedger.member_id == prof.membership_id),
        )
    else:
        cond = RewardLedger.member_profile_id == prof.id
    total = session.execute(
        select(func.coalesce(func.sum(RewardLedger.points_delta), 0)).where(
            RewardLedger.space_id == space_id,
            cond,
        )
    ).scalar_one()
    return int(total or 0)


def redeem_rewards(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    member_id: uuid.UUID | None = None,
    points: int = 1,
    reason: str = "",
    member_profile_id: uuid.UUID | None = None,
    actor_role_name: str | None = None,
) -> RewardLedger:
    """
    Redeems reward points enforcing the Product Owner's approved `OD-02` delegation policy:
    - Self-redemption: allowed for `OWNER` and `MEMBER`.
    - Passive profile (`membership_id IS NULL`): allowed for `OWNER` only (`MEMBER` -> 403).
    - Another linked member (`membership_id != actor_id`): denied (`403`) for BOTH `OWNER` and `MEMBER`.
    """
    if points < 1:
        raise TaskValidationError("Redeem points must be >= 1")

    from app.services.identity_service import get_linked_profile_id_for_membership

    role_upper = (actor_role_name or "").upper()
    target_profile: MemberProfile | None = None
    target_member_id: uuid.UUID | None = None

    if member_profile_id is not None:
        target_profile = validate_active_profile(session, space_id, member_profile_id)
        target_member_id = target_profile.membership_id
    else:
        target_member_id = member_id or actor_id
        _validate_space_foreign_keys(session=session, space_id=space_id, assignee_id=target_member_id)
        linked_pid = get_linked_profile_id_for_membership(session, space_id, target_member_id)
        if linked_pid is not None:
            target_profile = session.execute(
                select(MemberProfile).where(
                    MemberProfile.id == linked_pid,
                    MemberProfile.space_id == space_id,
                )
            ).scalar_one_or_none()

    # Enforce PO-approved OD-02 conservative redemption rule
    is_self = target_member_id is not None and target_member_id == actor_id
    is_passive = target_profile is not None and target_profile.membership_id is None
    if not is_self:
        if is_passive:
            if role_upper and role_upper != "OWNER":
                raise TaskPermissionError(
                    "Forbidden: Only Space OWNER may redeem rewards on behalf of a passive household profile"
                )
        else:
            raise TaskPermissionError(
                "Forbidden: Redeeming rewards on behalf of another linked Space member is not permitted"
            )

    # Serialize concurrent redemptions on PostgreSQL via row lock
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        if target_profile is not None:
            session.execute(
                select(MemberProfile.id)
                .where(MemberProfile.id == target_profile.id, MemberProfile.space_id == space_id)
                .with_for_update()
            ).scalar_one_or_none()
        elif target_member_id is not None:
            session.execute(
                select(User.id)
                .where(User.id == target_member_id, User.space_id == space_id)
                .with_for_update()
            ).scalar_one_or_none()

    if target_profile is not None:
        balance = get_profile_reward_balance(session, space_id, target_profile.id)
    else:
        balance = get_member_reward_balance(session, space_id, target_member_id)  # type: ignore[arg-type]

    if balance < points:
        raise TaskValidationError(f"Insufficient reward points: balance is {balance}, requested {points}")

    entry = RewardLedger(
        id=uuid.uuid4(),
        space_id=space_id,
        member_id=target_member_id,
        member_profile_id=target_profile.id if target_profile is not None else None,
        instance_id=None,
        points_delta=-points,
        reason_code="REWARD_REDEEMED",
        reason=reason.strip()[:255],
    )
    session.add(entry)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="REWARD_REDEEMED",
        payload={
            "ledger_id": str(entry.id),
            "member_id": str(target_member_id) if target_member_id else None,
            "member_profile_id": str(target_profile.id) if target_profile is not None else None,
            "points_redeemed": points,
            "reason_code": "REWARD_REDEEMED",
            "new_balance": balance - points,
        },
    )
    return entry
