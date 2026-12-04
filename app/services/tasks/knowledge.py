from __future__ import annotations

from typing import Any

from app.models.tasks import TaskDefinition
from app.schemas.tasks import KCSCompletionUpdates, KnowledgeContentSchema


def _normalize_knowledge_content(raw: dict[str, Any] | KnowledgeContentSchema | None) -> dict[str, list[str]]:
    if isinstance(raw, KnowledgeContentSchema):
        return {
            "steps": list(raw.steps),
            "pitfalls": list(raw.pitfalls),
            "equipment_notes": list(raw.equipment_notes),
        }
    data = raw or {}
    return {
        "steps": [str(s).strip() for s in (data.get("steps") or []) if str(s).strip()],
        "pitfalls": [str(p).strip() for p in (data.get("pitfalls") or []) if str(p).strip()],
        "equipment_notes": [str(n).strip() for n in (data.get("equipment_notes") or []) if str(n).strip()],
    }


def _apply_kcs_updates(
    task_def: TaskDefinition,
    actual_minutes: int | None,
    kcs_updates: KCSCompletionUpdates | dict[str, Any] | None,
) -> dict[str, Any]:
    if not kcs_updates:
        return {}

    upd = (
        kcs_updates
        if isinstance(kcs_updates, KCSCompletionUpdates)
        else KCSCompletionUpdates.model_validate(kcs_updates)
    )
    applied: dict[str, Any] = {}

    if upd.update_estimate and actual_minutes is not None and actual_minutes >= 1:
        task_def.estimated_minutes = actual_minutes
        applied["estimated_minutes"] = actual_minutes

    content = _normalize_knowledge_content(task_def.knowledge_content)
    content_changed = False

    def _append_items(bucket: str, raw_val: str | list[str] | None) -> None:
        nonlocal content_changed
        if not raw_val:
            return
        values = [raw_val] if isinstance(raw_val, str) else list(raw_val)
        added: list[str] = []
        for item in values:
            cleaned = str(item).strip()
            if cleaned and cleaned not in content[bucket]:
                content[bucket].append(cleaned)
                added.append(cleaned)
                content_changed = True
        if added:
            applied[f"appended_{bucket}"] = added

    _append_items("steps", upd.append_step)
    _append_items("pitfalls", upd.append_pitfall)
    _append_items("equipment_notes", upd.append_equipment_note)

    if content_changed:
        # Reassign full dict so SQLAlchemy tracks JSONB modification
        task_def.knowledge_content = content

    if upd.mark_verified:
        task_def.knowledge_status = "VERIFIED"
        applied["knowledge_status"] = "VERIFIED"

    return applied
