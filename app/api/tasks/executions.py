from __future__ import annotations

import json
import uuid

from flask import jsonify, request
from pydantic import ValidationError
from sqlalchemy import func, select

from app.api.tasks.common import (
    _filter_matching_definition_ids,
    _load_space_lookup_maps,
    _parse_context_filter_args,
    _resolve_space_id,
    _serialize_instance,
    tasks_bp,
)
from app.core.authorization import authorize_space_access
from app.core.module_registry import require_module_enabled
from app.database import get_db_session
from app.models.identity import MemberProfile, Role, SpaceMembership, User
from app.models.tasks import RewardLedger, TaskInstance
from app.schemas.tasks import (
    KCSCompletionUpdates,
    MemberRewardBalanceOut,
    RewardLedgerOut,
    RewardRedeemInput,
    RewardSummaryOut,
    TaskInstanceClaimInput,
    TaskInstanceCompleteInput,
    TaskInstanceSkipInput,
    TaskInstanceSnoozeInput,
)
from app.services.identity_service import derive_default_display_name
from app.services.people_service import effective_profile_status
from app.services.tasks import (
    TaskNotFoundError,
    TaskPermissionError,
    TaskValidationError,
    claim_task_instance,
    complete_task_instance,
    get_member_reward_balance,
    get_profile_reward_balance,
    promote_due_scheduled_instances,
    redeem_rewards,
    skip_task_instance,
    snooze_task_instance,
)


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances", methods=["GET"])
@tasks_bp.route("/api/tasks/instances", methods=["GET"])
def list_task_instances(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:read")
    require_module_enabled(target_space_id, "tasks", session=session)

    try:
        target_container_id, target_asset_id, include_subcontainers = _parse_context_filter_args()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    # Automatically promote any SCHEDULED instances whose available_at <= now
    promoted = promote_due_scheduled_instances(session, target_space_id)
    if promoted:
        session.commit()

    view = request.args.get("view", "").strip().lower()
    assigned_to_param = request.args.get("assigned_to", "").strip()

    stmt = select(TaskInstance).where(TaskInstance.space_id == target_space_id)

    if view == "ready_now":
        stmt = stmt.where(TaskInstance.status.in_(["OPEN", "IN_PROGRESS", "SNOOZED"]))
    elif view == "scheduled_waiting":
        stmt = stmt.where(TaskInstance.status == "SCHEDULED")
    elif view == "bounty_pool":
        stmt = stmt.where(
            TaskInstance.status.in_(["OPEN", "IN_PROGRESS", "SNOOZED"]),
            TaskInstance.assigned_to.is_(None),
        )
    elif view in ("history", "completed"):
        stmt = stmt.where(TaskInstance.status.in_(["DONE", "SKIPPED"]))

    if assigned_to_param:
        if assigned_to_param.lower() == "me":
            stmt = stmt.where(TaskInstance.assigned_to == user.id)
        else:
            try:
                assignee_uuid = uuid.UUID(assigned_to_param)
            except ValueError:
                return jsonify({"error": "Invalid assigned_to UUID"}), 400
            stmt = stmt.where(TaskInstance.assigned_to == assignee_uuid)

    stmt = stmt.order_by(TaskInstance.available_at.asc(), TaskInstance.created_at.desc())
    instances = session.execute(stmt).scalars().all()

    defs_map, items_map, containers_map, users_map = _load_space_lookup_maps(
        session, target_space_id, include_users=True
    )

    if target_container_id is not None or target_asset_id is not None:
        matching_def_ids = _filter_matching_definition_ids(
            defs_map,
            items_map,
            containers_map,
            container_id=target_container_id,
            asset_id=target_asset_id,
            include_subcontainers=include_subcontainers,
        )
        instances = [inst for inst in instances if inst.task_def_id in matching_def_ids]

    all_instances_in_space = session.execute(
        select(TaskInstance.id, TaskInstance.task_def_id).where(TaskInstance.space_id == target_space_id)
    ).all()
    parent_titles_map = {
        row_id: defs_map[row_def_id].title
        for row_id, row_def_id in all_instances_in_space
        if row_def_id in defs_map
    }

    return jsonify(
        [
            _serialize_instance(
                session,
                target_space_id,
                inst,
                defs_map,
                items_map,
                containers_map,
                users_map,
                parent_titles_map,
            )
            for inst in instances
        ]
    ), 200


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/complete", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/complete", methods=["POST"])
def complete_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceCompleteInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    # Merge flat KCS inline fields with nested kcs_updates
    merged_kcs = KCSCompletionUpdates(
        update_estimate=bool(
            payload.update_estimate or (payload.kcs_updates.update_estimate if payload.kcs_updates else False)
        ),
        append_step=(
            payload.append_step
            if payload.append_step is not None
            else (payload.kcs_updates.append_step if payload.kcs_updates else None)
        ),
        append_pitfall=(
            payload.append_pitfall
            if payload.append_pitfall is not None
            else (payload.kcs_updates.append_pitfall if payload.kcs_updates else None)
        ),
        append_equipment_note=(
            payload.append_equipment_note
            if payload.append_equipment_note is not None
            else (payload.kcs_updates.append_equipment_note if payload.kcs_updates else None)
        ),
        mark_verified=bool(
            payload.mark_verified or (payload.kcs_updates.mark_verified if payload.kcs_updates else False)
        ),
    )

    try:
        result = complete_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            member_id=None if payload.beneficiary_profile_id else (payload.member_id or user.id),
            beneficiary_profile_id=payload.beneficiary_profile_id,
            actor_id=user.id,
            actual_minutes=payload.actual_minutes,
            kcs_updates=merged_kcs,
            triggered_optional_rules=payload.triggered_optional_rules,
            completion_notes=payload.completion_notes,
        )
        session.commit()

        defs_map, items_map, containers_map, users_map = _load_space_lookup_maps(
            session, target_space_id, include_users=True
        )
        return jsonify(
            {
                "instance": _serialize_instance(
                    session,
                    target_space_id,
                    result["instance"],
                    defs_map,
                    items_map,
                    containers_map,
                    users_map,
                ),
                "points_earned": result["points_earned"],
                "bonus_applied": result["bonus_applied"],
                "next_recurrence_instance": (
                    _serialize_instance(
                        session,
                        target_space_id,
                        result["next_recurrence_instance"],
                        defs_map,
                        items_map,
                        containers_map,
                        users_map,
                    )
                    if result["next_recurrence_instance"]
                    else None
                ),
                "spawned_follow_ups": [
                    _serialize_instance(
                        session,
                        target_space_id,
                        child,
                        defs_map,
                        items_map,
                        containers_map,
                        users_map,
                    )
                    for child in result["spawned_follow_ups"]
                ],
                "deducted_resources": result["deducted_resources"],
            }
        ), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/snooze", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/snooze", methods=["POST"])
def snooze_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceSnoozeInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        inst = snooze_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            actor_id=user.id,
            new_due_at=payload.due_at,
            snooze_minutes=payload.snooze_minutes,
        )
        session.commit()
        return jsonify(_serialize_instance(session, target_space_id, inst)), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/skip", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/skip", methods=["POST"])
def skip_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceSkipInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        result = skip_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            actor_id=user.id,
            reason=payload.reason,
        )
        session.commit()
        defs_map, items_map, containers_map, users_map = _load_space_lookup_maps(
            session, target_space_id, include_users=True
        )
        return jsonify(
            {
                "instance": _serialize_instance(
                    session,
                    target_space_id,
                    result["instance"],
                    defs_map,
                    items_map,
                    containers_map,
                    users_map,
                ),
                "points_earned": 0,
                "next_recurrence_instance": (
                    _serialize_instance(
                        session,
                        target_space_id,
                        result["next_recurrence_instance"],
                        defs_map,
                        items_map,
                        containers_map,
                        users_map,
                    )
                    if result["next_recurrence_instance"]
                    else None
                ),
            }
        ), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/tasks/instances/<uuid:instance_id>/claim", methods=["POST"])
@tasks_bp.route("/api/tasks/instances/<uuid:instance_id>/claim", methods=["POST"])
def claim_instance_endpoint(instance_id: uuid.UUID, space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, _ = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True) or {}
    try:
        payload = TaskInstanceClaimInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        inst = claim_task_instance(
            session=session,
            space_id=target_space_id,
            instance_id=instance_id,
            member_id=None if payload.profile_id else (payload.member_id or user.id),
            profile_id=payload.profile_id,
            actor_id=user.id,
        )
        session.commit()
        return jsonify(_serialize_instance(session, target_space_id, inst)), 200
    except TaskNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@tasks_bp.route("/api/spaces/<uuid:space_id>/rewards/summary", methods=["GET"])
@tasks_bp.route("/api/rewards/summary", methods=["GET"])
def rewards_summary_endpoint(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    authorize_space_access(session, target_space_id, required_capability="space:read")
    require_module_enabled(target_space_id, "tasks", session=session)

    roles = session.execute(select(Role).where(Role.space_id == target_space_id)).scalars().all()
    role_name_by_id = {r.id: r.name for r in roles}
    memberships = session.execute(
        select(SpaceMembership).where(SpaceMembership.space_id == target_space_id)
    ).scalars().all()
    mem_by_id = {m.id: m for m in memberships}

    profiles = session.execute(
        select(MemberProfile)
        .where(MemberProfile.space_id == target_space_id)
        .order_by(MemberProfile.created_at.asc(), MemberProfile.id.asc())
    ).scalars().all()
    prof_by_id = {p.id: p for p in profiles}
    prof_by_mem_id = {p.membership_id: p for p in profiles if p.membership_id is not None}

    member_summaries: list[MemberRewardBalanceOut] = []
    covered_user_ids: set[uuid.UUID] = set()

    for prof in profiles:
        eff = effective_profile_status(prof)
        if prof.membership_id is not None:
            covered_user_ids.add(prof.membership_id)
        if eff != "ACTIVE":
            continue
        mem = mem_by_id.get(prof.membership_id) if prof.membership_id is not None else None
        is_linked = mem is not None and mem.status == "ACTIVE"
        role_name = role_name_by_id.get(mem.role_id) if mem is not None else None
        member_summaries.append(
            MemberRewardBalanceOut(
                member_id=prof.membership_id,
                profile_id=prof.id,
                display_name=prof.display_name or "Member",
                profile_kind=prof.profile_kind,
                is_linked=is_linked,
                role_name=role_name,
                balance=get_profile_reward_balance(session, target_space_id, prof.id),
            )
        )

    # Read-only fallback for legacy test fixtures that inserted User rows without MemberProfile
    legacy_users = session.execute(
        select(User).where(User.space_id == target_space_id).order_by(User.id.asc())
    ).scalars().all()
    users_by_id = {u.id: u for u in legacy_users}
    for u in legacy_users:
        if u.id in covered_user_ids or u.id in mem_by_id:
            continue
        r_name = role_name_by_id.get(u.role_id)
        member_summaries.append(
            MemberRewardBalanceOut(
                member_id=u.id,
                profile_id=None,
                display_name=derive_default_display_name(u.email, fallback=r_name or "Member"),
                profile_kind="RESIDENT",
                is_linked=True,
                role_name=r_name,
                balance=get_member_reward_balance(session, target_space_id, u.id),
            )
        )

    recent_entries = session.execute(
        select(RewardLedger)
        .where(RewardLedger.space_id == target_space_id)
        .order_by(RewardLedger.created_at.desc())
        .limit(50)
    ).scalars().all()

    recent_out: list[RewardLedgerOut] = []
    for entry in recent_entries:
        display_name: str | None = None
        if entry.member_profile_id is not None and entry.member_profile_id in prof_by_id:
            p = prof_by_id[entry.member_profile_id]
            display_name = None if p.status == "ERASED" else p.display_name
        elif entry.member_id is not None and entry.member_id in prof_by_mem_id:
            p = prof_by_mem_id[entry.member_id]
            display_name = None if p.status == "ERASED" else p.display_name
        elif entry.member_id is not None and entry.member_id in users_by_id:
            u = users_by_id[entry.member_id]
            display_name = derive_default_display_name(u.email, fallback="Member")

        recent_out.append(
            RewardLedgerOut(
                id=entry.id,
                space_id=entry.space_id,
                member_id=entry.member_id,
                member_profile_id=entry.member_profile_id,
                member_display_name=display_name,
                instance_id=entry.instance_id,
                points_delta=entry.points_delta,
                reason_code=entry.reason_code,
                reason=entry.reason,
                created_at=entry.created_at,
            )
        )

    summary = RewardSummaryOut(
        space_id=target_space_id,
        members=member_summaries,
        recent_ledger=recent_out,
    )
    return jsonify(summary.model_dump(mode="json")), 200


@tasks_bp.route("/api/spaces/<uuid:space_id>/rewards/redeem", methods=["POST"])
@tasks_bp.route("/api/rewards/redeem", methods=["POST"])
def rewards_redeem_endpoint(space_id: uuid.UUID | None = None):
    try:
        target_space_id = _resolve_space_id(space_id)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    session = get_db_session()
    user, role = authorize_space_access(session, target_space_id, required_capability="space:write")
    require_module_enabled(target_space_id, "tasks", session=session)

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = RewardRedeemInput.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        entry = redeem_rewards(
            session=session,
            space_id=target_space_id,
            actor_id=user.id,
            member_id=None if payload.member_profile_id else (payload.member_id or user.id),
            member_profile_id=payload.member_profile_id,
            actor_role_name=role.name,
            points=payload.points,
            reason=payload.reason,
        )
        session.commit()

        if entry.member_profile_id is not None:
            new_balance = get_profile_reward_balance(session, target_space_id, entry.member_profile_id)
            prof = session.execute(
                select(MemberProfile).where(
                    MemberProfile.id == entry.member_profile_id,
                    MemberProfile.space_id == target_space_id,
                )
            ).scalar_one_or_none()
            display_name = prof.display_name if (prof and prof.status != "ERASED") else None
        else:
            new_balance = get_member_reward_balance(session, target_space_id, entry.member_id)  # type: ignore[arg-type]
            member = session.execute(
                select(User).where(User.id == entry.member_id, User.space_id == target_space_id)
            ).scalar_one_or_none()
            display_name = derive_default_display_name(member.email) if member else None

        ledger_out = RewardLedgerOut(
            id=entry.id,
            space_id=entry.space_id,
            member_id=entry.member_id,
            member_profile_id=entry.member_profile_id,
            member_display_name=display_name,
            instance_id=entry.instance_id,
            points_delta=entry.points_delta,
            reason_code=entry.reason_code,
            reason=entry.reason,
            created_at=entry.created_at,
        )
        return jsonify(
            {
                "ledger_entry": ledger_out.model_dump(mode="json"),
                "new_balance": new_balance,
            }
        ), 201
    except TaskPermissionError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 403
    except TaskValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
