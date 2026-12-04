from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Container, Item
from app.models.tasks import TaskDefinition, TaskInstance
from app.schemas.inventory import (
    LifecycleAlertOut,
    LifecycleAlertsResponseOut,
    LifecycleAlertsSummaryOut,
)
from app.schemas.tasks import KnowledgeContentSchema, TaskDefinitionCreate
from app.services.event_service import emit_event
from app.services.procurement_service import _build_container_map, _resolve_container_path

INACTIVE_ALERT_STATUSES: set[str] = {
    "CONSUMED",
    "DISPOSED",
    "LOST",
    "ARCHIVED",
    "DAMAGED",
}
ACTIVE_TASK_INSTANCE_STATUSES: tuple[str, ...] = (
    "SCHEDULED",
    "OPEN",
    "IN_PROGRESS",
    "SNOOZED",
)


class LifecycleNotFoundError(LookupError):
    """Raised when an item for a lifecycle operation is not found in space (404)."""


class LifecycleValidationError(ValueError):
    """Raised when lifecycle query or task creation payload is invalid (400)."""


def parse_iso_date(raw: Any) -> date | None:
    if raw is None or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if len(cleaned) < 10:
        return None
    try:
        return date.fromisoformat(cleaned[:10])
    except ValueError:
        return None


def classify_days_severity(days_remaining: int, domain: str) -> str:
    if days_remaining < 0:
        return "OVERDUE"
    critical_days = 2 if (domain or "").upper() == "FOOD" else 7
    if days_remaining <= critical_days:
        return "CRITICAL"
    return "UPCOMING"


def _find_open_task_map(
    session: Session, space_id: uuid.UUID
) -> dict[uuid.UUID, tuple[TaskDefinition, TaskInstance]]:
    rows = session.execute(
        select(TaskDefinition, TaskInstance)
        .join(TaskInstance, TaskInstance.task_def_id == TaskDefinition.id)
        .where(
            TaskDefinition.space_id == space_id,
            TaskDefinition.is_archived.is_(False),
            TaskDefinition.asset_id.is_not(None),
            TaskInstance.space_id == space_id,
            TaskInstance.status.in_(ACTIVE_TASK_INSTANCE_STATUSES),
        )
        .order_by(TaskInstance.created_at.desc())
    ).all()
    mapping: dict[uuid.UUID, tuple[TaskDefinition, TaskInstance]] = {}
    for td, ti in rows:
        if td.asset_id and td.asset_id not in mapping:
            mapping[td.asset_id] = (td, ti)
    return mapping


def list_lifecycle_alerts(
    session: Session,
    space_id: uuid.UUID,
    domain: str | None = None,
    within_days: int | None = None,
    today: date | None = None,
) -> LifecycleAlertsResponseOut:
    if within_days is not None and within_days < 0:
        raise LifecycleValidationError("within_days cannot be negative")

    ref_today = today or date.today()

    stmt = select(Item).where(
        Item.space_id == space_id,
        Item.status.notin_(INACTIVE_ALERT_STATUSES),
    )
    if domain and domain.strip().upper() != "ALL":
        domains = [d.strip().upper() for d in domain.split(",") if d.strip()]
        if domains:
            stmt = stmt.where(Item.domain.in_(domains))

    items = list(session.execute(stmt).scalars().all())
    if not items:
        return LifecycleAlertsResponseOut(
            alerts=[],
            summary=LifecycleAlertsSummaryOut(),
        )

    container_map = _build_container_map(session, space_id)
    open_task_map = _find_open_task_map(session, space_id)

    alerts: list[LifecycleAlertOut] = []

    for item in items:
        meta = item.item_metadata or {}
        if not isinstance(meta, dict):
            meta = {}

        eff_window = within_days if within_days is not None else (7 if item.domain == "FOOD" else 30)
        cpath, cname = _resolve_container_path(item.container_id, container_map)
        linked_pair = open_task_map.get(item.id)
        linked_def = linked_pair[0] if linked_pair else None
        linked_inst = linked_pair[1] if linked_pair else None

        candidates: list[tuple[str, date, str | None]] = []

        exp_date = parse_iso_date(meta.get("expiry_date"))
        if exp_date is not None:
            exp_kind = str(meta.get("expiry_kind") or "BEST_BEFORE").strip().upper()
            candidates.append(("EXPIRY", exp_date, exp_kind))

        srv_date = parse_iso_date(meta.get("next_service_date"))
        if srv_date is not None:
            candidates.append(("SERVICE", srv_date, None))

        war_date = parse_iso_date(meta.get("warranty_until"))
        if war_date is not None:
            candidates.append(("WARRANTY", war_date, None))

        is_opened = bool(meta.get("opened"))
        is_perishable = bool(meta.get("perishable", True))
        if item.domain == "FOOD" and is_opened and is_perishable:
            opened_date = parse_iso_date(meta.get("opened_at"))
            if opened_date is not None:
                use_by_opened = opened_date + timedelta(days=4)
                if exp_date is None or use_by_opened < exp_date:
                    if (ref_today - opened_date).days >= 4 or (use_by_opened - ref_today).days <= eff_window:
                        candidates.append(("OPENED_PERISHABLE", use_by_opened, None))

        qty_dec = Decimal(str(item.quantity if item.quantity is not None else "0.00")).quantize(
            Decimal("0.01")
        )

        for alert_type, target_date, exp_kind in candidates:
            days_rem = (target_date - ref_today).days
            if days_rem > eff_window:
                continue
            severity = classify_days_severity(days_rem, item.domain)
            alerts.append(
                LifecycleAlertOut(
                    item_id=item.id,
                    item_name=item.name,
                    domain=item.domain,
                    alert_type=alert_type,
                    expiry_kind=exp_kind,
                    due_date=target_date.isoformat(),
                    days_remaining=days_rem,
                    severity=severity,
                    container_id=item.container_id,
                    container_name=cname or "Ukjent",
                    container_path=cpath or "Ukjent plassering",
                    quantity=qty_dec,
                    unit=item.unit or "pcs",
                    status=item.status,
                    precision_level=item.precision_level or "CONFIRMED",
                    opened=is_opened,
                    linked_task_def_id=linked_def.id if linked_def else None,
                    linked_task_instance_id=linked_inst.id if linked_inst else None,
                    linked_task_title=linked_def.title if linked_def else None,
                )
            )

    alerts.sort(key=lambda a: (a.days_remaining, a.item_name.lower(), a.alert_type))

    overdue_count = sum(1 for a in alerts if a.severity == "OVERDUE")
    critical_count = sum(1 for a in alerts if a.severity == "CRITICAL")
    upcoming_count = sum(1 for a in alerts if a.severity == "UPCOMING")

    return LifecycleAlertsResponseOut(
        alerts=alerts,
        summary=LifecycleAlertsSummaryOut(
            overdue_count=overdue_count,
            critical_count=critical_count,
            upcoming_count=upcoming_count,
            total_count=len(alerts),
        ),
    )


def create_task_from_lifecycle_alert(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    item_id: uuid.UUID,
    alert_type: str | None = None,
) -> dict[str, Any]:
    from app.services.tasks import create_task_definition

    item = session.execute(
        select(Item).where(Item.id == item_id, Item.space_id == space_id)
    ).scalar_one_or_none()
    if not item:
        raise LifecycleNotFoundError("Item not found in this space")

    open_map = _find_open_task_map(session, space_id)
    if item.id in open_map:
        existing_def, existing_inst = open_map[item.id]
        return {
            "created_new": False,
            "task_def_id": str(existing_def.id),
            "task_instance_id": str(existing_inst.id),
            "title": existing_def.title,
            "status": existing_inst.status,
        }

    meta = item.item_metadata if isinstance(item.item_metadata, dict) else {}
    resolved_type = alert_type.strip().upper() if alert_type and alert_type.strip() else None
    if not resolved_type:
        if parse_iso_date(meta.get("next_service_date")) is not None:
            resolved_type = "SERVICE"
        elif parse_iso_date(meta.get("warranty_until")) is not None:
            resolved_type = "WARRANTY"
        elif parse_iso_date(meta.get("expiry_date")) is not None:
            resolved_type = "EXPIRY"
        elif meta.get("opened"):
            resolved_type = "OPENED_PERISHABLE"
        else:
            resolved_type = "EXPIRY"

    due_date_obj: date | None = None
    if resolved_type == "SERVICE":
        due_date_obj = parse_iso_date(meta.get("next_service_date"))
    elif resolved_type == "WARRANTY":
        due_date_obj = parse_iso_date(meta.get("warranty_until"))
    elif resolved_type == "EXPIRY":
        due_date_obj = parse_iso_date(meta.get("expiry_date"))
    elif resolved_type == "OPENED_PERISHABLE":
        opened_d = parse_iso_date(meta.get("opened_at"))
        if opened_d is not None:
            due_date_obj = opened_d + timedelta(days=4)

    due_dt = (
        datetime(due_date_obj.year, due_date_obj.month, due_date_obj.day, 12, 0, tzinfo=timezone.utc)
        if due_date_obj is not None
        else None
    )

    if resolved_type == "EXPIRY" and item.domain == "FOOD":
        title = f"Kontroller / bruk før utløp: {item.name}"
        category = "Holdbarhetskontroll"
        steps = [f"Kontroller kvalitet og lukt på {item.name}", "Bruk i måltid eller registrer som matsvinn"]
    elif resolved_type == "OPENED_PERISHABLE":
        title = f"Bruk åpnet vare: {item.name}"
        category = "Holdbarhetskontroll"
        steps = [f"Vurder åpnet {item.name} i kjøkkenet"]
    elif resolved_type in ("SERVICE", "WARRANTY"):
        title = f"Vedlikehold / kontroll: {item.name}"
        category = "Vedlikehold"
        steps = [
            f"Inspiser {item.name} ({resolved_type.lower()})",
            "Oppdater neste service- eller utløpsdato i metadata etter utført kontroll",
        ]
    else:
        title = f"Kontroller utløp: {item.name}"
        category = "Vedlikehold"
        steps = [f"Kontroller utløpsdato for {item.name}"]

    payload = TaskDefinitionCreate(
        title=title[:200],
        summary=f"Opprettet automatisk fra {resolved_type}-varsel for {item.name}.",
        asset_id=item.id,
        container_id=item.container_id,
        category=category,
        estimated_minutes=15,
        difficulty_weight=1,
        knowledge_status="DRAFT",
        knowledge_content=KnowledgeContentSchema(steps=steps, pitfalls=[], equipment_notes=[]),
        create_immediate_instance=True,
        initial_due_at=due_dt,
    )
    task_def, instance = create_task_definition(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        payload=payload,
        create_immediate_instance=True,
    )

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="LIFECYCLE_ALERT_TASK_CREATED",
        payload={
            "item_id": str(item.id),
            "item_name": item.name,
            "alert_type": resolved_type,
            "due_date": due_date_obj.isoformat() if due_date_obj else None,
            "task_def_id": str(task_def.id),
            "task_instance_id": str(instance.id) if instance else None,
        },
    )

    return {
        "created_new": True,
        "task_def_id": str(task_def.id),
        "task_instance_id": str(instance.id) if instance else None,
        "title": task_def.title,
        "status": instance.status if instance else "OPEN",
    }
