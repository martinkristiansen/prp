from __future__ import annotations

import uuid
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.lifecycle_hooks import register_profile_lifecycle_hook
from app.models.identity import MemberProfile
from app.models.tasks import TaskDefinition, TaskInstance


class TasksProfileLifecycleHook:
    """
    Synchronous Tasks domain cleanup hook (`PPL-024`, `OD-16`).
    Clears mutable task pointers (`default_assignee_*`, `last_assigned_*`, and open `TaskInstance` assignments)
    when a `MemberProfile` is archived or erased — even when the `tasks` module is disabled (`OD-22`).
    Historical `DONE`/`SKIPPED` instances and append-only `RewardLedger` entries are never mutated.
    """

    def _clear_mutable_task_assignments(
        self,
        session: Session,
        space_id: uuid.UUID,
        profile_id: uuid.UUID,
    ) -> None:
        membership_id = session.execute(
            select(MemberProfile.membership_id).where(
                MemberProfile.id == profile_id,
                MemberProfile.space_id == space_id,
            )
        ).scalar_one_or_none()

        # Clear default_assignee_profile_id / last_assigned_profile_id
        session.execute(
            update(TaskDefinition)
            .where(
                TaskDefinition.space_id == space_id,
                TaskDefinition.default_assignee_profile_id == profile_id,
            )
            .values(default_assignee_profile_id=None, default_assignee_id=None)
        )
        session.execute(
            update(TaskDefinition)
            .where(
                TaskDefinition.space_id == space_id,
                TaskDefinition.last_assigned_profile_id == profile_id,
            )
            .values(last_assigned_profile_id=None, last_assigned_member_id=None)
        )

        # Unassign pending/open TaskInstances back to bounty pool (never touch DONE/SKIPPED)
        session.execute(
            update(TaskInstance)
            .where(
                TaskInstance.space_id == space_id,
                TaskInstance.assigned_profile_id == profile_id,
                TaskInstance.status.notin_(("DONE", "SKIPPED")),
            )
            .values(assigned_profile_id=None, assigned_to=None)
        )

        # Also clear any legacy membership_id pointers if profile was linked
        if membership_id is not None:
            session.execute(
                update(TaskDefinition)
                .where(
                    TaskDefinition.space_id == space_id,
                    TaskDefinition.default_assignee_id == membership_id,
                )
                .values(default_assignee_id=None, default_assignee_profile_id=None)
            )
            session.execute(
                update(TaskDefinition)
                .where(
                    TaskDefinition.space_id == space_id,
                    TaskDefinition.last_assigned_member_id == membership_id,
                )
                .values(last_assigned_member_id=None, last_assigned_profile_id=None)
            )
            session.execute(
                update(TaskInstance)
                .where(
                    TaskInstance.space_id == space_id,
                    TaskInstance.assigned_to == membership_id,
                    TaskInstance.status.notin_(("DONE", "SKIPPED")),
                )
                .values(assigned_to=None, assigned_profile_id=None)
            )

        session.flush()

    def on_profile_deactivated(
        self,
        session: Session,
        space_id: uuid.UUID,
        profile_id: uuid.UUID,
        reason: str,
    ) -> None:
        self._clear_mutable_task_assignments(session, space_id, profile_id)

    def on_profile_erased(
        self,
        session: Session,
        space_id: uuid.UUID,
        profile_id: uuid.UUID,
    ) -> None:
        self._clear_mutable_task_assignments(session, space_id, profile_id)


register_profile_lifecycle_hook(TasksProfileLifecycleHook())
