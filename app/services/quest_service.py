from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.module_registry import (
    ModuleDisabledError,
    is_module_enabled,
    list_enabled_module_keys,
)
from app.models.events import Event
from app.models.food import Recipe
from app.models.identity import Space
from app.models.inventory import Item
from app.models.media import MediaAttachment
from app.models.tasks import RewardLedger, TaskDefinition
from app.schemas.tasks import DataQualityQuestOut, QuestsOverviewOut
from app.services.event_service import emit_event
from app.services.lifecycle_service import INACTIVE_ALERT_STATUSES
from app.services.tasks import get_profile_reward_balance


class QuestNotFoundError(LookupError):
    """Raised when quest_key is unknown (404)."""


class QuestAlreadyClaimedError(ValueError):
    """Raised when a quest milestone was already claimed in the Space (409)."""


class QuestNotEligibleError(ValueError):
    """Raised when a quest milestone target has not been reached yet (400)."""


@dataclass(frozen=True)
class QuestDefinition:
    quest_key: str
    track: str
    milestone_target: int
    points_reward: int
    target_module: str


QUEST_CATALOG: tuple[QuestDefinition, ...] = (
    QuestDefinition("PHOTO_3", "PHOTOS", 3, 15, "inventory"),
    QuestDefinition("PHOTO_10", "PHOTOS", 10, 25, "inventory"),
    QuestDefinition("FOOD_CONFIRM_3", "FOOD_STOCK", 3, 10, "food"),
    QuestDefinition("FOOD_CONFIRM_10", "FOOD_STOCK", 10, 20, "food"),
    QuestDefinition("ASSET_ENRICH_5", "ASSET_ENRICH", 5, 15, "inventory"),
    QuestDefinition("ASSET_ENRICH_15", "ASSET_ENRICH", 15, 25, "inventory"),
    QuestDefinition("KCS_VERIFY_1", "KCS_VERIFY", 1, 10, "tasks"),
    QuestDefinition("KCS_VERIFY_5", "KCS_VERIFY", 5, 20, "tasks"),
)

QUESTS_BY_KEY: dict[str, QuestDefinition] = {q.quest_key: q for q in QUEST_CATALOG}
TRACK_ORDER: tuple[str, ...] = ("PHOTOS", "FOOD_STOCK", "ASSET_ENRICH", "KCS_VERIFY")


def _compute_track_counts(session: Session, space_id: uuid.UUID) -> dict[str, int]:
    media_rows = session.execute(
        select(
            MediaAttachment.item_id,
            MediaAttachment.container_id,
            MediaAttachment.recipe_id,
            MediaAttachment.task_definition_id,
        ).where(
            MediaAttachment.space_id == space_id,
            MediaAttachment.media_kind == "IMAGE",
        )
    ).all()
    photo_entities: set[tuple[str, uuid.UUID]] = set()
    for item_id, container_id, recipe_id, task_definition_id in media_rows:
        if item_id is not None:
            photo_entities.add(("item", item_id))
        elif container_id is not None:
            photo_entities.add(("container", container_id))
        elif recipe_id is not None:
            photo_entities.add(("recipe", recipe_id))
        elif task_definition_id is not None:
            photo_entities.add(("task_definition", task_definition_id))

    active_items = (
        session.execute(
            select(Item.domain, Item.precision_level, Item.tags, Item.item_metadata).where(
                Item.space_id == space_id,
                Item.status.notin_(INACTIVE_ALERT_STATUSES),
            )
        )
        .all()
    )
    food_confirmed_count = 0
    asset_enriched_count = 0
    for domain, precision_level, tags, meta in active_items:
        if domain == "FOOD":
            if precision_level == "CONFIRMED":
                food_confirmed_count += 1
        elif domain in ("ASSET", "CONSUMABLE"):
            has_tags = bool(tags and len(tags) > 0)
            has_meta = False
            if isinstance(meta, dict):
                has_meta = any(
                    not str(k).startswith("_") and v not in (None, "", [], {})
                    for k, v in meta.items()
                )
            if has_tags or has_meta:
                asset_enriched_count += 1

    verified_tasks = (
        session.execute(
            select(TaskDefinition.id).where(
                TaskDefinition.space_id == space_id,
                TaskDefinition.is_archived.is_(False),
                TaskDefinition.knowledge_status == "VERIFIED",
            )
        )
        .scalars()
        .all()
    )
    verified_recipes = (
        session.execute(
            select(Recipe.id).where(
                Recipe.space_id == space_id,
                Recipe.is_archived.is_(False),
                Recipe.knowledge_status == "VERIFIED",
            )
        )
        .scalars()
        .all()
    )

    return {
        "PHOTOS": len(photo_entities),
        "FOOD_STOCK": food_confirmed_count,
        "ASSET_ENRICH": asset_enriched_count,
        "KCS_VERIFY": len(verified_tasks) + len(verified_recipes),
    }


def _get_claimed_keys(session: Session, space_id: uuid.UUID) -> set[str]:
    payloads = (
        session.execute(
            select(Event.payload).where(
                Event.space_id == space_id,
                Event.event_type == "DATA_QUALITY_QUEST_COMPLETED",
            )
        )
        .scalars()
        .all()
    )
    claimed: set[str] = set()
    for p in payloads:
        if isinstance(p, dict):
            key = p.get("quest_key")
            if isinstance(key, str) and key in QUESTS_BY_KEY:
                claimed.add(key)
    return claimed


def get_quests_overview(session: Session, space_id: uuid.UUID) -> QuestsOverviewOut:
    enabled_modules = set(list_enabled_module_keys(session, space_id))
    counts = _compute_track_counts(session, space_id)
    claimed_keys = _get_claimed_keys(session, space_id)

    quest_cards: list[DataQualityQuestOut] = []
    claimable_count = 0

    for track in TRACK_ORDER:
        milestones = [
            q for q in QUEST_CATALOG if q.track == track and q.target_module in enabled_modules
        ]
        if not milestones:
            continue
        current = counts.get(track, 0)

        active_q = next((q for q in milestones if q.quest_key not in claimed_keys), milestones[-1])
        is_claimed = active_q.quest_key in claimed_keys
        if is_claimed:
            status = "CLAIMED"
        elif current >= active_q.milestone_target:
            status = "CLAIMABLE"
            claimable_count += 1
        else:
            status = "IN_PROGRESS"

        pct = min(100, int((current / active_q.milestone_target) * 100)) if active_q.milestone_target > 0 else 100
        quest_cards.append(
            DataQualityQuestOut(
                quest_key=active_q.quest_key,
                track=active_q.track,
                milestone_target=active_q.milestone_target,
                current_count=current,
                progress_percent=pct,
                points_reward=active_q.points_reward,
                status=status,
                target_module=active_q.target_module,
            )
        )

    return QuestsOverviewOut(
        quests=quest_cards,
        claimable_count=claimable_count,
        claimed_count=len(claimed_keys),
    )


def claim_quest(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    quest_key: str,
) -> dict[str, Any]:
    cleaned_key = (quest_key or "").strip().upper()
    q_def = QUESTS_BY_KEY.get(cleaned_key)
    if not q_def:
        raise QuestNotFoundError(f"Unknown data quality quest '{quest_key}'")

    if not is_module_enabled(session, space_id, q_def.target_module):
        raise ModuleDisabledError(space_id, q_def.target_module)

    # Serialize concurrent quest claims per Space on PostgreSQL via row lock
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        session.execute(
            select(Space.id).where(Space.id == space_id).with_for_update()
        ).scalar_one_or_none()

    claimed_keys = _get_claimed_keys(session, space_id)
    if q_def.quest_key in claimed_keys:
        raise QuestAlreadyClaimedError(f"Quest '{q_def.quest_key}' has already been claimed in this space")

    counts = _compute_track_counts(session, space_id)
    current = counts.get(q_def.track, 0)
    if current < q_def.milestone_target:
        raise QuestNotEligibleError(
            f"Quest '{q_def.quest_key}' requires {q_def.milestone_target} (currently {current})"
        )

    from app.services.tasks.common import TaskValidationError, resolve_active_participation_profile

    try:
        prof = resolve_active_participation_profile(session, space_id, membership_id=actor_id)
    except TaskValidationError as exc:
        raise QuestNotEligibleError(str(exc)) from exc
    profile_id = prof.id

    ledger_row = RewardLedger(
        id=uuid.uuid4(),
        space_id=space_id,
        member_profile_id=profile_id,
        instance_id=None,
        points_delta=q_def.points_reward,
        reason_code="QUEST_CLAIMED",
        reason=f"Data Quality Quest: {q_def.quest_key}",
    )
    session.add(ledger_row)
    session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="DATA_QUALITY_QUEST_COMPLETED",
        payload={
            "quest_key": q_def.quest_key,
            "track": q_def.track,
            "milestone_target": q_def.milestone_target,
            "points_awarded": q_def.points_reward,
            "member_id": str(actor_id),
            "member_profile_id": str(profile_id),
        },
    )
    session.flush()

    new_balance = get_profile_reward_balance(session, space_id, profile_id)
    overview = get_quests_overview(session, space_id)
    return {
        "quest_key": q_def.quest_key,
        "points_awarded": q_def.points_reward,
        "new_balance": new_balance,
        "overview": overview.model_dump(mode="json"),
    }
