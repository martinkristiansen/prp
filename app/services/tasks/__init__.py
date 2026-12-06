from app.services.tasks.chaining import (
    _spawn_next_recurrence_if_needed,
    add_follow_up_rule,
    compute_next_recurrence_due_at,
    promote_due_scheduled_instances,
    validate_followup_dag,
)
from app.services.tasks.common import (
    TaskCycleValidationError,
    TaskNotFoundError,
    TaskPermissionError,
    TaskValidationError,
    _task_def_event_context,
    _validate_recurrence_payload,
    _validate_space_foreign_keys,
    calculate_base_points,
    ensure_utc,
    resolve_assignee_for_definition,
    resolve_assignee_profile_for_definition,
    validate_active_profile,
)
from app.services.tasks.definitions import (
    create_quick_task,
    create_task_definition,
    update_task_definition,
)
from app.services.tasks.executions import (
    _deduct_consumable_resources,
    claim_task_instance,
    complete_task_instance,
    create_task_instance,
    get_member_reward_balance,
    get_profile_reward_balance,
    redeem_rewards,
    skip_task_instance,
    snooze_task_instance,
)
from app.services.tasks.knowledge import (
    _apply_kcs_updates,
    _normalize_knowledge_content,
)
from app.services.tasks import lifecycle as _tasks_lifecycle  # noqa: F401 - registers ProfileLifecycleHook

__all__ = [
    "TaskValidationError",
    "TaskPermissionError",
    "TaskCycleValidationError",
    "TaskNotFoundError",
    "ensure_utc",
    "calculate_base_points",
    "resolve_assignee_for_definition",
    "resolve_assignee_profile_for_definition",
    "validate_active_profile",
    "create_task_definition",
    "create_quick_task",
    "update_task_definition",
    "create_task_instance",
    "validate_followup_dag",
    "add_follow_up_rule",
    "promote_due_scheduled_instances",
    "compute_next_recurrence_due_at",
    "complete_task_instance",
    "snooze_task_instance",
    "skip_task_instance",
    "claim_task_instance",
    "get_member_reward_balance",
    "get_profile_reward_balance",
    "redeem_rewards",
]
