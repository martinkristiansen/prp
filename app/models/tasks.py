import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    event as sa_event,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.models.base import Base, SpaceScopedMixin, TimestampMixin

VALID_KNOWLEDGE_STATUSES: set[str] = {"DRAFT", "VERIFIED"}
VALID_ASSIGNMENT_MODES: set[str] = {"DIRECT", "ROUND_ROBIN", "BOUNTY_POOL"}
VALID_RECURRENCE_MODES: set[str] = {"FIXED", "FLOATING", "TRIGGER"}
VALID_FOLLOWUP_ASSIGNMENT_MODES: set[str] = {"INHERIT_PREVIOUS", "BOUNTY_POOL", "USE_TARGET_DEFAULT"}
VALID_INSTANCE_STATUSES: set[str] = {"SCHEDULED", "OPEN", "IN_PROGRESS", "SNOOZED", "DONE", "SKIPPED"}
VALID_REWARD_REASON_CODES: set[str] = {
    "TASK_COMPLETED",
    "QUEST_CLAIMED",
    "REWARD_REDEEMED",
    "MANUAL_ADJUSTMENT",
}


def _default_knowledge_content() -> dict:
    return {"steps": [], "pitfalls": [], "equipment_notes": []}


class TaskDefinition(SpaceScopedMixin, TimestampMixin, Base):
    __tablename__ = "task_definitions"
    __table_args__ = (
        CheckConstraint("estimated_minutes >= 1", name="ck_task_def_est_min"),
        CheckConstraint("difficulty_weight >= 1 AND difficulty_weight <= 5", name="ck_task_def_diff_weight"),
        CheckConstraint("base_points >= 0", name="ck_task_def_base_points"),
        CheckConstraint("knowledge_status IN ('DRAFT', 'VERIFIED')", name="ck_task_def_knowledge_status"),
        CheckConstraint(
            "default_assignment_mode IN ('DIRECT', 'ROUND_ROBIN', 'BOUNTY_POOL')",
            name="ck_task_def_assignment_mode",
        ),
        ForeignKeyConstraint(
            ["space_id", "default_assignee_profile_id"],
            ["member_profiles.space_id", "member_profiles.id"],
            name="fk_task_def_default_assignee_profile",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["space_id", "last_assigned_profile_id"],
            ["member_profiles.space_id", "member_profiles.id"],
            name="fk_task_def_last_assigned_profile",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    container_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("containers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)

    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    difficulty_weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    base_points: Mapped[int] = mapped_column(Integer, nullable=False, default=10)

    knowledge_status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    knowledge_content: Mapped[dict] = mapped_column(JSONB, nullable=False, default=_default_knowledge_content)

    default_assignment_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="BOUNTY_POOL")
    default_assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    last_assigned_member_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    default_assignee_profile_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    last_assigned_profile_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    recurrence_rule: Mapped["RecurrenceRule | None"] = relationship(
        "RecurrenceRule", back_populates="task_definition", uselist=False, cascade="all, delete-orphan"
    )
    resource_requirements: Mapped[list["TaskResourceRequirement"]] = relationship(
        "TaskResourceRequirement", back_populates="task_definition", cascade="all, delete-orphan"
    )
    follow_up_rules: Mapped[list["TaskFollowUpRule"]] = relationship(
        "TaskFollowUpRule",
        foreign_keys="TaskFollowUpRule.source_task_def_id",
        back_populates="source_task_definition",
        cascade="all, delete-orphan",
        order_by="TaskFollowUpRule.sort_order",
    )
    incoming_follow_up_rules: Mapped[list["TaskFollowUpRule"]] = relationship(
        "TaskFollowUpRule",
        foreign_keys="TaskFollowUpRule.target_task_def_id",
        back_populates="target_task_definition",
        cascade="all, delete-orphan",
    )
    instances: Mapped[list["TaskInstance"]] = relationship(
        "TaskInstance", back_populates="task_definition", cascade="all, delete-orphan"
    )
    asset: Mapped["Item | None"] = relationship("Item", foreign_keys=[asset_id])
    container: Mapped["Container | None"] = relationship("Container", foreign_keys=[container_id])
    default_assignee: Mapped["User | None"] = relationship("User", foreign_keys=[default_assignee_id])

    @validates("title")
    def validate_title(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Task title cannot be empty or whitespace only")
            return val
        return value

    @validates("knowledge_status")
    def validate_knowledge_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_KNOWLEDGE_STATUSES:
                raise ValueError(f"Invalid knowledge_status '{value}'. Allowed: {sorted(VALID_KNOWLEDGE_STATUSES)}")
            return val
        return value

    @validates("default_assignment_mode")
    def validate_assignment_mode(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ASSIGNMENT_MODES:
                raise ValueError(f"Invalid assignment_mode '{value}'. Allowed: {sorted(VALID_ASSIGNMENT_MODES)}")
            return val
        return value

    @validates("estimated_minutes")
    def validate_estimated_minutes(self, key, value):
        if value is not None and value < 1:
            raise ValueError("estimated_minutes must be >= 1")
        return value

    @validates("difficulty_weight")
    def validate_difficulty_weight(self, key, value):
        if value is not None and not (1 <= value <= 5):
            raise ValueError("difficulty_weight must be between 1 and 5")
        return value

    @validates("base_points")
    def validate_base_points(self, key, value):
        if value is not None and value < 0:
            raise ValueError("base_points must be >= 0")
        return value


class TaskResourceRequirement(SpaceScopedMixin, Base):
    __tablename__ = "task_resource_requirements"
    __table_args__ = (
        CheckConstraint("quantity_needed >= 0", name="ck_task_res_req_qty_non_negative"),
        CheckConstraint(
            "resource_id IS NOT NULL OR template_id IS NOT NULL OR ingredient_key IS NOT NULL",
            name="ck_task_res_req_target_present",
        ),
        Index("idx_task_resource_req_space", "space_id", "task_def_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_def_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), nullable=True, index=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="CASCADE"), nullable=True, index=True
    )
    ingredient_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    quantity_needed: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1.00"))
    is_consumable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    task_definition: Mapped["TaskDefinition"] = relationship("TaskDefinition", back_populates="resource_requirements")
    resource: Mapped["Item | None"] = relationship("Item", foreign_keys=[resource_id])
    template: Mapped["ItemTemplate | None"] = relationship("ItemTemplate", foreign_keys=[template_id])

    @validates("quantity_needed")
    def validate_quantity_needed(self, key, value):
        if value is not None and value < 0:
            raise ValueError("quantity_needed cannot be negative")
        return value


class RecurrenceRule(SpaceScopedMixin, Base):
    __tablename__ = "recurrence_rules"
    __table_args__ = (
        CheckConstraint("mode IN ('FIXED', 'FLOATING', 'TRIGGER')", name="ck_recurrence_mode"),
        CheckConstraint("interval_days IS NULL OR interval_days >= 1", name="ck_recurrence_interval_days"),
        CheckConstraint("grace_period_days >= 0", name="ck_recurrence_grace_period"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_def_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="FLOATING")
    rrule_string: Mapped[str | None] = mapped_column(String(255), nullable=True)
    interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trigger_condition: Mapped[str | None] = mapped_column(String(255), nullable=True)
    grace_period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    task_definition: Mapped["TaskDefinition"] = relationship("TaskDefinition", back_populates="recurrence_rule")

    @validates("mode")
    def validate_mode(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_RECURRENCE_MODES:
                raise ValueError(f"Invalid recurrence mode '{value}'. Allowed: {sorted(VALID_RECURRENCE_MODES)}")
            return val
        return value


class TaskFollowUpRule(SpaceScopedMixin, Base):
    __tablename__ = "task_follow_up_rules"
    __table_args__ = (
        CheckConstraint("source_task_def_id <> target_task_def_id", name="no_self_followup"),
        CheckConstraint("delay_minutes >= 0", name="ck_followup_delay_non_negative"),
        CheckConstraint("due_window_minutes IS NULL OR due_window_minutes >= 1", name="ck_followup_due_window_pos"),
        CheckConstraint(
            "assignment_mode IN ('INHERIT_PREVIOUS', 'BOUNTY_POOL', 'USE_TARGET_DEFAULT')",
            name="ck_followup_assignment_mode",
        ),
        Index("idx_followup_source", "space_id", "source_task_def_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_task_def_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False
    )
    target_task_def_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False
    )
    trigger_status: Mapped[str] = mapped_column(String(20), nullable=False, default="DONE")
    delay_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    due_window_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assignment_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="USE_TARGET_DEFAULT")
    is_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    source_task_definition: Mapped["TaskDefinition"] = relationship(
        "TaskDefinition", foreign_keys=[source_task_def_id], back_populates="follow_up_rules"
    )
    target_task_definition: Mapped["TaskDefinition"] = relationship(
        "TaskDefinition", foreign_keys=[target_task_def_id], back_populates="incoming_follow_up_rules"
    )

    @validates("assignment_mode")
    def validate_assignment_mode(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_FOLLOWUP_ASSIGNMENT_MODES:
                raise ValueError(
                    f"Invalid follow-up assignment_mode '{value}'. Allowed: {sorted(VALID_FOLLOWUP_ASSIGNMENT_MODES)}"
                )
            return val
        return value


class TaskInstance(SpaceScopedMixin, Base):
    __tablename__ = "task_instances"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SCHEDULED', 'OPEN', 'IN_PROGRESS', 'SNOOZED', 'DONE', 'SKIPPED')",
            name="ck_task_instance_status",
        ),
        CheckConstraint("actual_minutes IS NULL OR actual_minutes >= 1", name="ck_task_instance_actual_min"),
        Index("idx_task_instances_status_avail", "space_id", "status", "available_at"),
        Index("idx_task_instances_chain_root", "chain_root_id"),
        ForeignKeyConstraint(
            ["space_id", "assigned_profile_id"],
            ["member_profiles.space_id", "member_profiles.id"],
            name="fk_task_inst_assigned_profile",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_def_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    assigned_profile_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")

    parent_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True
    )
    chain_root_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True
    )

    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    task_definition: Mapped["TaskDefinition"] = relationship("TaskDefinition", back_populates="instances")
    assignee: Mapped["User | None"] = relationship("User", foreign_keys=[assigned_to])
    parent_instance: Mapped["TaskInstance | None"] = relationship(
        "TaskInstance", foreign_keys=[parent_instance_id], remote_side=[id]
    )
    chain_root: Mapped["TaskInstance | None"] = relationship(
        "TaskInstance", foreign_keys=[chain_root_id], remote_side=[id]
    )

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_INSTANCE_STATUSES:
                raise ValueError(f"Invalid task instance status '{value}'. Allowed: {sorted(VALID_INSTANCE_STATUSES)}")
            return val
        return value


class RewardLedger(SpaceScopedMixin, Base):
    __tablename__ = "reward_ledger"
    __table_args__ = (
        Index("idx_reward_ledger_member", "space_id", "member_id", "created_at"),
        Index("idx_reward_ledger_profile", "space_id", "member_profile_id", "created_at"),
        ForeignKeyConstraint(
            ["space_id", "member_profile_id"],
            ["member_profiles.space_id", "member_profiles.id"],
            name="fk_reward_ledger_member_profile",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "member_id IS NOT NULL OR member_profile_id IS NOT NULL",
            name="ck_reward_ledger_target_present",
        ),
        CheckConstraint(
            "reason_code IS NULL OR reason_code IN ('TASK_COMPLETED', 'QUEST_CLAIMED', 'REWARD_REDEEMED', 'MANUAL_ADJUSTMENT')",
            name="ck_reward_ledger_reason_code",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    member_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    member_profile_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    instance_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True
    )
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    member: Mapped["User | None"] = relationship("User", foreign_keys=[member_id])
    instance: Mapped["TaskInstance | None"] = relationship("TaskInstance", foreign_keys=[instance_id])


@sa_event.listens_for(RewardLedger, "before_update")
def _prevent_reward_ledger_orm_update(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: RewardLedger is append-only. UPDATE is strictly forbidden.")


@sa_event.listens_for(RewardLedger, "before_delete")
def _prevent_reward_ledger_orm_delete(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: RewardLedger is append-only. DELETE is strictly forbidden.")
