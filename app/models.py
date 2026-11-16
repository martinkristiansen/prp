import uuid
from datetime import datetime
from sqlalchemy import String, Text, Numeric, Integer, Boolean, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, Index, func, event as sa_event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, validates
from sqlalchemy.dialects.postgresql import UUID, JSONB

VALID_ITEM_STATUSES: set[str] = {
    "AVAILABLE",
    "IN_USE",
    "CONSUMED",
    "LOST",
    "DAMAGED",
    "DISPOSED",
    "ARCHIVED",
    "MAINTENANCE",
    "RESERVED",
    "BORROWED",
    "STORED",
}

VALID_KNOWLEDGE_STATUSES: set[str] = {"DRAFT", "VERIFIED"}
VALID_ASSIGNMENT_MODES: set[str] = {"DIRECT", "ROUND_ROBIN", "BOUNTY_POOL"}
VALID_RECURRENCE_MODES: set[str] = {"FIXED", "FLOATING", "TRIGGER"}
VALID_FOLLOWUP_ASSIGNMENT_MODES: set[str] = {"INHERIT_PREVIOUS", "BOUNTY_POOL", "USE_TARGET_DEFAULT"}
VALID_INSTANCE_STATUSES: set[str] = {"SCHEDULED", "OPEN", "IN_PROGRESS", "SNOOZED", "DONE", "SKIPPED"}

class Base(DeclarativeBase):
    pass

class Space(Base):
    __tablename__ = "spaces"
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("space_id", "name", name="uq_space_role_name"),
    )
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False) # f.eks. OWNER, MEMBER

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("space_id", "subject_id", name="uq_space_user_subject"),
    )
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), nullable=False)
    subject_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    
    role: Mapped["Role"] = relationship("Role", lazy="joined")
    # Auth håndteres eksternt (Header), så vi lagrer ikke passord.


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_space_id_timestamp", "space_id", "timestamp"),
    )
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


@sa_event.listens_for(Event, "before_update")
def _prevent_event_orm_update(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: Events are append-only. UPDATE is strictly forbidden.")


@sa_event.listens_for(Event, "before_delete")
def _prevent_event_orm_delete(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: Events are append-only. DELETE is strictly forbidden.")


class Container(Base):
    __tablename__ = "containers"
    __table_args__ = (
        UniqueConstraint("space_id", "code", name="uq_space_container_code"),
    )
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("containers.id"), nullable=True, index=True)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str | None] = mapped_column(String(50), nullable=True) # Unik QR/Slug per space
    container_type: Mapped[str] = mapped_column(String(30), nullable=False) # LOCATION, CONTAINER, etc.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    
    # Selvrefererende relasjon for å hente under-bokser (barn)
    children: Mapped[list["Container"]] = relationship("Container", backref="parent", remote_side=[id])

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Container name cannot be empty or whitespace only")
            return val
        return value

    @validates("code")
    def validate_code(self, key, value):
        if value is not None:
            val = value.strip()
            return val if val else None
        return None

class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_items_quantity_non_negative"),
    )
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    container_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("containers.id"), nullable=False, index=True)
    
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), default=1.00)
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    status: Mapped[str] = mapped_column(String(30), default="AVAILABLE")
    
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Merk: Kolonnen i DB heter 'metadata', men vi kaller egenskapen 'item_metadata' i Python for å unngå konflikt med SQLAlchemy Base.metadata
    item_metadata: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Item name cannot be empty or whitespace only")
            return val
        return value

    @validates("quantity")
    def validate_quantity(self, key, value):
        if value is not None and value < 0:
            raise ValueError("Item quantity cannot be negative")
        return value

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ITEM_STATUSES:
                raise ValueError(f"Invalid item status '{value}'. Allowed: {sorted(VALID_ITEM_STATUSES)}")
            return val
        return value


# ---------------------------------------------------------------------------
# Task, Knowledge (KCS), Recurrence, Chaining & Reward Models
# ---------------------------------------------------------------------------

def _default_knowledge_content() -> dict:
    return {"steps": [], "pitfalls": [], "equipment_notes": []}


class TaskDefinition(Base):
    __tablename__ = "task_definitions"
    __table_args__ = (
        CheckConstraint("estimated_minutes >= 1", name="ck_task_def_est_min"),
        CheckConstraint("difficulty_weight >= 1 AND difficulty_weight <= 5", name="ck_task_def_diff_weight"),
        CheckConstraint("base_points >= 0", name="ck_task_def_base_points"),
        CheckConstraint("knowledge_status IN ('DRAFT', 'VERIFIED')", name="ck_task_def_knowledge_status"),
        CheckConstraint("default_assignment_mode IN ('DIRECT', 'ROUND_ROBIN', 'BOUNTY_POOL')", name="ck_task_def_assignment_mode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"), nullable=True, index=True)
    container_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("containers.id", ondelete="SET NULL"), nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)

    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    difficulty_weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    base_points: Mapped[int] = mapped_column(Integer, nullable=False, default=10)

    knowledge_status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    knowledge_content: Mapped[dict] = mapped_column(JSONB, nullable=False, default=_default_knowledge_content)

    default_assignment_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="BOUNTY_POOL")
    default_assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    last_assigned_member_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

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


class TaskResourceRequirement(Base):
    __tablename__ = "task_resource_requirements"
    __table_args__ = (
        CheckConstraint("quantity_needed >= 0", name="ck_task_res_req_qty_non_negative"),
        Index("idx_task_resource_req_space", "space_id", "task_def_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    task_def_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity_needed: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=1.00)
    is_consumable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    task_definition: Mapped["TaskDefinition"] = relationship("TaskDefinition", back_populates="resource_requirements")
    resource: Mapped["Item"] = relationship("Item", foreign_keys=[resource_id])

    @validates("quantity_needed")
    def validate_quantity_needed(self, key, value):
        if value is not None and value < 0:
            raise ValueError("quantity_needed cannot be negative")
        return value


class RecurrenceRule(Base):
    __tablename__ = "recurrence_rules"
    __table_args__ = (
        CheckConstraint("mode IN ('FIXED', 'FLOATING', 'TRIGGER')", name="ck_recurrence_mode"),
        CheckConstraint("interval_days IS NULL OR interval_days >= 1", name="ck_recurrence_interval_days"),
        CheckConstraint("grace_period_days >= 0", name="ck_recurrence_grace_period"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    task_def_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False, unique=True)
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


class TaskFollowUpRule(Base):
    __tablename__ = "task_follow_up_rules"
    __table_args__ = (
        CheckConstraint("source_task_def_id <> target_task_def_id", name="no_self_followup"),
        CheckConstraint("delay_minutes >= 0", name="ck_followup_delay_non_negative"),
        CheckConstraint("due_window_minutes IS NULL OR due_window_minutes >= 1", name="ck_followup_due_window_pos"),
        CheckConstraint("assignment_mode IN ('INHERIT_PREVIOUS', 'BOUNTY_POOL', 'USE_TARGET_DEFAULT')", name="ck_followup_assignment_mode"),
        Index("idx_followup_source", "space_id", "source_task_def_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    source_task_def_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False)
    target_task_def_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False)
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


class TaskInstance(Base):
    __tablename__ = "task_instances"
    __table_args__ = (
        CheckConstraint("status IN ('SCHEDULED', 'OPEN', 'IN_PROGRESS', 'SNOOZED', 'DONE', 'SKIPPED')", name="ck_task_instance_status"),
        CheckConstraint("actual_minutes IS NULL OR actual_minutes >= 1", name="ck_task_instance_actual_min"),
        Index("idx_task_instances_status_avail", "space_id", "status", "available_at"),
        Index("idx_task_instances_chain_root", "chain_root_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    task_def_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")

    parent_instance_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True)
    chain_root_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True)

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


class RewardLedger(Base):
    __tablename__ = "reward_ledger"
    __table_args__ = (
        Index("idx_reward_ledger_member", "space_id", "member_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    instance_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    member: Mapped["User"] = relationship("User", foreign_keys=[member_id])
    instance: Mapped["TaskInstance | None"] = relationship("TaskInstance", foreign_keys=[instance_id])


@sa_event.listens_for(RewardLedger, "before_update")
def _prevent_reward_ledger_orm_update(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: RewardLedger is append-only. UPDATE is strictly forbidden.")


@sa_event.listens_for(RewardLedger, "before_delete")
def _prevent_reward_ledger_orm_delete(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: RewardLedger is append-only. DELETE is strictly forbidden.")