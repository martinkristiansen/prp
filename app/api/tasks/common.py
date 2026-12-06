from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from flask import Blueprint, request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.identity import MemberProfile
from app.models.inventory import Container, Item, ItemTemplate
from app.models.tasks import (
    TaskDefinition,
    TaskFollowUpRule,
    TaskInstance,
    TaskResourceRequirement,
)
from app.schemas.tasks import (
    TaskDefinitionOut,
    TaskFollowUpRuleOut,
    TaskInstanceOut,
    TaskResourceRequirementOut,
)
from app.services.food_service import resolve_ingredient_key
from app.services.media_service import build_primary_media_maps
from app.services.tasks import ensure_utc
from app.services.unit_service import convert_quantity, normalize_unit_key

tasks_bp = Blueprint("tasks", __name__)

LOW_STOCK_INACTIVE_STATUSES: set[str] = {
    "CONSUMED",
    "LOST",
    "DAMAGED",
    "DISPOSED",
    "ARCHIVED",
}


def _resolve_container_path(
    container_id: uuid.UUID | None,
    containers_by_id: dict[uuid.UUID, Container],
) -> str | None:
    if not container_id or container_id not in containers_by_id:
        return None
    chain: list[str] = []
    visited: set[uuid.UUID] = set()
    ptr: Container | None = containers_by_id[container_id]
    while ptr and ptr.id not in visited:
        visited.add(ptr.id)
        chain.append(ptr.name)
        ptr = containers_by_id.get(ptr.parent_id) if ptr.parent_id else None
    chain.reverse()
    return " > ".join(chain) if chain else None


def _collect_subtree_container_ids(
    root_container_id: uuid.UUID,
    containers_by_id: dict[uuid.UUID, Container],
) -> set[uuid.UUID]:
    if root_container_id not in containers_by_id:
        return set()
    children_by_parent: dict[uuid.UUID, list[uuid.UUID]] = {}
    for cid, container in containers_by_id.items():
        if container.parent_id is not None:
            children_by_parent.setdefault(container.parent_id, []).append(cid)

    subtree: set[uuid.UUID] = set()
    stack = [root_container_id]
    while stack:
        current = stack.pop()
        if current not in subtree:
            subtree.add(current)
            stack.extend(children_by_parent.get(current, []))
    return subtree


def _filter_matching_definition_ids(
    defs_by_id: dict[uuid.UUID, TaskDefinition],
    items_by_id: dict[uuid.UUID, Item],
    containers_by_id: dict[uuid.UUID, Container],
    container_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
    include_subcontainers: bool = False,
) -> set[uuid.UUID]:
    matching = set(defs_by_id.keys())

    if container_id is not None:
        if container_id not in containers_by_id:
            return set()
        target_cids = (
            _collect_subtree_container_ids(container_id, containers_by_id)
            if include_subcontainers
            else {container_id}
        )
        target_item_ids = {
            iid for iid, item in items_by_id.items() if item.container_id in target_cids
        }
        matching = {
            did
            for did in matching
            if defs_by_id[did].container_id in target_cids
            or (defs_by_id[did].asset_id is not None and defs_by_id[did].asset_id in target_item_ids)
        }

    if asset_id is not None:
        if asset_id not in items_by_id:
            return set()
        matching = {did for did in matching if defs_by_id[did].asset_id == asset_id}

    return matching


def _resolve_space_id(space_id: uuid.UUID | None = None) -> uuid.UUID:
    if space_id is not None:
        return space_id
    raw = request.args.get("space_id")
    if not raw:
        body = request.get_json(silent=True)
        if isinstance(body, dict) and body.get("space_id"):
            raw = str(body["space_id"])
    if not raw:
        raw = os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111")
    return uuid.UUID(str(raw).strip())


def _serialize_resource_req(
    req: TaskResourceRequirement,
    items_by_id: dict[uuid.UUID, Item],
    containers_by_id: dict[uuid.UUID, Container] | None = None,
    templates_by_id: dict[uuid.UUID, ItemTemplate] | None = None,
) -> dict[str, Any]:
    needed = Decimal(str(req.quantity_needed)).quantize(Decimal("0.01"))
    tpl = templates_by_id.get(req.template_id) if (req.template_id and templates_by_id) else None

    # Generic template_id / ingredient_key requirement
    if req.resource_id is None:
        target_unit = req.unit or (tpl.default_unit if tpl else "pcs")
        norm_key = req.ingredient_key
        if not norm_key and tpl is not None:
            tpl_meta = tpl.default_metadata if isinstance(tpl.default_metadata, dict) else {}
            raw_k = tpl_meta.get("ingredient_key")
            norm_key = (
                raw_k.strip().lower() if isinstance(raw_k, str) and raw_k.strip() else tpl.name.strip().lower()
            )
        agg = Decimal("0.00")
        norm_target_u = normalize_unit_key(target_unit)
        for it in items_by_id.values():
            if (it.status or "").strip().upper() in LOW_STOCK_INACTIVE_STATUSES:
                continue
            matches = (req.template_id is not None and it.template_id == req.template_id) or (
                norm_key is not None
                and it.domain == "FOOD"
                and resolve_ingredient_key(it, templates_by_id) == norm_key
            )
            if not matches:
                continue
            qty = Decimal(str(it.quantity if it.quantity is not None else "0.00")).quantize(Decimal("0.01"))
            if normalize_unit_key(it.unit) == norm_target_u:
                agg += qty
            else:
                conv = convert_quantity(qty, it.unit, target_unit)
                if conv is not None:
                    agg += conv
        agg = agg.quantize(Decimal("0.01"))
        display_name = tpl.name if tpl else (req.ingredient_key or "Generisk ressurs")
        is_low_stock = bool(req.is_consumable and agg < needed)
        out = TaskResourceRequirementOut(
            id=req.id,
            space_id=req.space_id,
            task_def_id=req.task_def_id,
            resource_id=None,
            template_id=req.template_id,
            template_name=tpl.name if tpl else None,
            ingredient_key=norm_key,
            quantity_needed=needed,
            is_consumable=req.is_consumable,
            resource_name=display_name,
            available_quantity=agg,
            unit=target_unit,
            status="AVAILABLE" if agg > Decimal("0.00") else "CONSUMED",
            is_low_stock=is_low_stock,
            container_id=None,
            container_name=None,
        )
        return out.model_dump(mode="json")

    item = items_by_id.get(req.resource_id)
    avail = (
        Decimal(str(item.quantity)).quantize(Decimal("0.01"))
        if item and item.quantity is not None
        else None
    )
    needed_in_item_unit = needed
    if item and req.unit and normalize_unit_key(req.unit) != normalize_unit_key(item.unit):
        conv_n = convert_quantity(needed, req.unit, item.unit)
        if conv_n is not None:
            needed_in_item_unit = conv_n

    status_upper = (item.status or "").strip().upper() if item else ""
    is_low_stock = bool(
        req.is_consumable
        and (
            item is None
            or status_upper in LOW_STOCK_INACTIVE_STATUSES
            or (avail is not None and avail < needed_in_item_unit)
        )
    )
    req_container_id = item.container_id if item else None
    req_container_name = (
        containers_by_id[req_container_id].name
        if (req_container_id and containers_by_id and req_container_id in containers_by_id)
        else None
    )
    out = TaskResourceRequirementOut(
        id=req.id,
        space_id=req.space_id,
        task_def_id=req.task_def_id,
        resource_id=req.resource_id,
        template_id=req.template_id,
        template_name=tpl.name if tpl else None,
        ingredient_key=req.ingredient_key,
        quantity_needed=needed,
        is_consumable=req.is_consumable,
        resource_name=item.name if item else None,
        available_quantity=avail,
        unit=req.unit or (item.unit if item else None),
        status=item.status if item else None,
        is_low_stock=is_low_stock,
        container_id=req_container_id,
        container_name=req_container_name,
    )
    return out.model_dump(mode="json")


def _serialize_followup_rule(
    rule: TaskFollowUpRule,
    defs_by_id: dict[uuid.UUID, TaskDefinition],
) -> dict[str, Any]:
    target = defs_by_id.get(rule.target_task_def_id)
    out = TaskFollowUpRuleOut(
        id=rule.id,
        space_id=rule.space_id,
        source_task_def_id=rule.source_task_def_id,
        target_task_def_id=rule.target_task_def_id,
        target_task_title=target.title if target else None,
        trigger_status=rule.trigger_status,
        delay_minutes=rule.delay_minutes,
        due_window_minutes=rule.due_window_minutes,
        assignment_mode=rule.assignment_mode,
        is_optional=rule.is_optional,
        sort_order=rule.sort_order,
        created_at=rule.created_at,
    )
    return out.model_dump(mode="json")


def _load_space_lookup_maps(
    session,
    space_id: uuid.UUID,
    include_users: bool = False,
) -> tuple[
    dict[uuid.UUID, TaskDefinition],
    dict[uuid.UUID, Item],
    dict[uuid.UUID, Container],
    dict[uuid.UUID, MemberProfile],
]:
    all_defs = (
        session.execute(
            select(TaskDefinition)
            .options(
                selectinload(TaskDefinition.recurrence_rule),
                selectinload(TaskDefinition.resource_requirements),
                selectinload(TaskDefinition.follow_up_rules),
            )
            .where(TaskDefinition.space_id == space_id)
        )
        .scalars()
        .all()
    )
    defs_by_id = {d.id: d for d in all_defs}
    items_by_id = {
        i.id: i
        for i in session.execute(select(Item).where(Item.space_id == space_id)).scalars().all()
    }
    containers_by_id = {
        c.id: c
        for c in session.execute(select(Container).where(Container.space_id == space_id)).scalars().all()
    }
    profiles_by_id = (
        {
            p.id: p
            for p in session.execute(
                select(MemberProfile).where(MemberProfile.space_id == space_id)
            ).scalars().all()
        }
        if include_users
        else {}
    )
    return defs_by_id, items_by_id, containers_by_id, profiles_by_id


def _serialize_definition(
    session,
    space_id: uuid.UUID,
    task_def: TaskDefinition,
    defs_by_id: dict[uuid.UUID, TaskDefinition] | None = None,
    items_by_id: dict[uuid.UUID, Item] | None = None,
    containers_by_id: dict[uuid.UUID, Container] | None = None,
) -> dict[str, Any]:
    if defs_by_id is None or items_by_id is None or containers_by_id is None:
        loaded_defs, loaded_items, loaded_containers, _ = _load_space_lookup_maps(
            session, space_id, include_users=False
        )
        defs_by_id = defs_by_id if defs_by_id is not None else loaded_defs
        items_by_id = items_by_id if items_by_id is not None else loaded_items
        containers_by_id = containers_by_id if containers_by_id is not None else loaded_containers

    templates_by_id = {
        t.id: t
        for t in session.execute(select(ItemTemplate).where(ItemTemplate.space_id == space_id)).scalars().all()
    }
    asset = items_by_id.get(task_def.asset_id) if task_def.asset_id else None
    container = containers_by_id.get(task_def.container_id) if task_def.container_id else None
    asset_container_id = asset.container_id if asset else None
    effective_container_id = task_def.container_id or asset_container_id
    reqs_out = [
        _serialize_resource_req(req, items_by_id, containers_by_id, templates_by_id)
        for req in (task_def.resource_requirements or [])
    ]
    low_stock_count = sum(1 for r in reqs_out if r["is_low_stock"])

    base_out = TaskDefinitionOut.model_validate(task_def).model_dump(mode="json")
    if task_def.default_assignee_profile_id is not None:
        prof = session.execute(
            select(MemberProfile).where(
                MemberProfile.id == task_def.default_assignee_profile_id,
                MemberProfile.space_id == space_id,
            )
        ).scalar_one_or_none()
        base_out["default_assignee_id"] = str(prof.membership_id) if (prof and prof.membership_id) else None
    if task_def.last_assigned_profile_id is not None:
        last_prof = session.execute(
            select(MemberProfile).where(
                MemberProfile.id == task_def.last_assigned_profile_id,
                MemberProfile.space_id == space_id,
            )
        ).scalar_one_or_none()
        base_out["last_assigned_member_id"] = (
            str(last_prof.membership_id) if (last_prof and last_prof.membership_id) else None
        )
    base_out["asset_name"] = asset.name if asset else None
    base_out["asset_container_id"] = str(asset_container_id) if asset_container_id else None
    base_out["container_name"] = container.name if container else None
    base_out["container_path"] = _resolve_container_path(effective_container_id, containers_by_id)
    base_out["resource_requirements"] = reqs_out
    base_out["has_low_stock_resources"] = low_stock_count > 0
    base_out["low_stock_resource_count"] = low_stock_count
    base_out["follow_up_rules"] = [
        _serialize_followup_rule(rule, defs_by_id)
        for rule in sorted(task_def.follow_up_rules or [], key=lambda r: (r.sort_order, str(r.id)))
    ]
    td_media = build_primary_media_maps(
        session, space_id, task_definition_ids=[task_def.id]
    )["task_definitions"].get(task_def.id)
    if td_media:
        base_out["primary_media_id"] = str(td_media["primary_media_id"])
        base_out["thumbnail_url"] = td_media["thumbnail_url"]
        base_out["image_url"] = td_media["image_url"]
        base_out["primary_media_origin"] = td_media.get("primary_media_origin")
    return base_out


def _serialize_instance(
    session,
    space_id: uuid.UUID,
    inst: TaskInstance,
    defs_by_id: dict[uuid.UUID, TaskDefinition] | None = None,
    items_by_id: dict[uuid.UUID, Item] | None = None,
    containers_by_id: dict[uuid.UUID, Container] | None = None,
    users_by_id: dict[uuid.UUID, MemberProfile] | None = None,
    parent_titles_by_id: dict[uuid.UUID, str] | None = None,
) -> dict[str, Any]:
    if defs_by_id is None or items_by_id is None or containers_by_id is None or users_by_id is None:
        loaded_defs, loaded_items, loaded_containers, loaded_profiles = _load_space_lookup_maps(
            session, space_id, include_users=(users_by_id is None)
        )
        defs_by_id = defs_by_id if defs_by_id is not None else loaded_defs
        items_by_id = items_by_id if items_by_id is not None else loaded_items
        containers_by_id = containers_by_id if containers_by_id is not None else loaded_containers
        users_by_id = users_by_id if users_by_id is not None else loaded_profiles

    task_def = defs_by_id.get(inst.task_def_id) or inst.task_definition
    asset = items_by_id.get(task_def.asset_id) if task_def and task_def.asset_id else None
    container = containers_by_id.get(task_def.container_id) if task_def and task_def.container_id else None
    prof = users_by_id.get(inst.assigned_profile_id) if inst.assigned_profile_id else None
    if prof is None and inst.assigned_profile_id is not None:
        prof = session.execute(
            select(MemberProfile).where(
                MemberProfile.id == inst.assigned_profile_id,
                MemberProfile.space_id == space_id,
            )
        ).scalar_one_or_none()

    parent_title: str | None = None
    if inst.parent_instance_id:
        if parent_titles_by_id is not None:
            parent_title = parent_titles_by_id.get(inst.parent_instance_id)
        else:
            parent_inst = session.execute(
                select(TaskInstance).where(
                    TaskInstance.id == inst.parent_instance_id,
                    TaskInstance.space_id == space_id,
                )
            ).scalar_one_or_none()
            if parent_inst and parent_inst.task_def_id in defs_by_id:
                parent_title = defs_by_id[parent_inst.task_def_id].title

    now_utc = datetime.now(timezone.utc)
    due_utc = ensure_utc(inst.due_at)
    bonus_eligible = bool(
        inst.parent_instance_id is not None
        and due_utc is not None
        and inst.status not in ("DONE", "SKIPPED")
        and now_utc <= due_utc
    )

    out = TaskInstanceOut.model_validate(inst).model_dump(mode="json")
    out["assigned_to"] = str(prof.membership_id) if (prof and prof.membership_id) else None
    out["assigned_to_email"] = None
    out["assigned_display_name"] = (
        prof.display_name if (prof is not None and prof.status != "ERASED") else None
    )
    out["parent_task_title"] = parent_title
    out["is_chained_deadline_bonus_eligible"] = bonus_eligible

    if task_def:
        templates_by_id = {
            t.id: t
            for t in session.execute(select(ItemTemplate).where(ItemTemplate.space_id == space_id)).scalars().all()
        }
        asset_container_id = asset.container_id if asset else None
        effective_container_id = task_def.container_id or asset_container_id
        reqs_out = [
            _serialize_resource_req(req, items_by_id, containers_by_id, templates_by_id)
            for req in (task_def.resource_requirements or [])
        ]
        low_stock_count = sum(1 for r in reqs_out if r["is_low_stock"])

        out["task_title"] = task_def.title
        out["task_summary"] = task_def.summary
        out["category"] = task_def.category
        out["estimated_minutes"] = task_def.estimated_minutes
        out["difficulty_weight"] = task_def.difficulty_weight
        out["base_points"] = task_def.base_points
        out["knowledge_status"] = task_def.knowledge_status
        out["knowledge_content"] = task_def.knowledge_content or {"steps": [], "pitfalls": [], "equipment_notes": []}
        out["asset_id"] = str(task_def.asset_id) if task_def.asset_id else None
        out["asset_name"] = asset.name if asset else None
        out["asset_container_id"] = str(asset_container_id) if asset_container_id else None
        out["container_id"] = str(task_def.container_id) if task_def.container_id else None
        out["container_name"] = container.name if container else None
        out["container_path"] = _resolve_container_path(effective_container_id, containers_by_id)
        out["resource_requirements"] = reqs_out
        out["has_low_stock_resources"] = low_stock_count > 0
        out["low_stock_resource_count"] = low_stock_count
        out["optional_follow_ups"] = [
            _serialize_followup_rule(rule, defs_by_id)
            for rule in sorted(task_def.follow_up_rules or [], key=lambda r: (r.sort_order, str(r.id)))
            if rule.is_optional
        ]
        td_media = build_primary_media_maps(
            session, space_id, task_definition_ids=[task_def.id]
        )["task_definitions"].get(task_def.id)
        if td_media:
            out["primary_media_id"] = str(td_media["primary_media_id"])
            out["thumbnail_url"] = td_media["thumbnail_url"]
            out["image_url"] = td_media["image_url"]
            out["primary_media_origin"] = td_media.get("primary_media_origin")

    return out


def _parse_context_filter_args() -> tuple[uuid.UUID | None, uuid.UUID | None, bool]:
    container_id_raw = request.args.get("container_id", "").strip()
    asset_id_raw = request.args.get("asset_id", "").strip()
    include_subcontainers = request.args.get("include_subcontainers", "false").lower() in ("1", "true", "yes")

    target_container_id: uuid.UUID | None = None
    target_asset_id: uuid.UUID | None = None

    if container_id_raw:
        try:
            target_container_id = uuid.UUID(container_id_raw)
        except ValueError as exc:
            raise ValueError("Invalid container_id UUID") from exc

    if asset_id_raw:
        try:
            target_asset_id = uuid.UUID(asset_id_raw)
        except ValueError as exc:
            raise ValueError("Invalid asset_id UUID") from exc

    return target_container_id, target_asset_id, include_subcontainers
