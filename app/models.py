import uuid
from datetime import datetime
from decimal import Decimal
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
VALID_PROCUREMENT_STATUSES: set[str] = {"SUGGESTED", "PLANNED", "IN_CART", "PURCHASED", "RECEIVED", "CANCELLED"}
ACTIVE_PROCUREMENT_STATUSES: set[str] = {"SUGGESTED", "PLANNED", "IN_CART"}
VALID_PROCUREMENT_SOURCES: set[str] = {"MANUAL", "TASK_RESTOCK", "LOW_STOCK", "MEAL_PLAN"}
VALID_TEMPLATE_DOMAINS: set[str] = {"ASSET", "CONSUMABLE", "FOOD"}
VALID_ITEM_DOMAINS: set[str] = VALID_TEMPLATE_DOMAINS
VALID_PRECISION_LEVELS: set[str] = {"CONFIRMED", "ESTIMATED", "AVAILABLE_ONLY", "UNCONFIRMED"}
VALID_WASTE_REASONS: set[str] = {"EXPIRED", "SPOILED", "LEFTOVERS", "OTHER"}
VALID_MEAL_SLOTS: set[str] = {"BREAKFAST", "LUNCH", "DINNER", "OTHER"}
VALID_MEAL_PLAN_STATUSES: set[str] = {"PLANNED", "COOKED", "SKIPPED"}
VALID_MEDIA_KINDS: set[str] = {"IMAGE", "DOCUMENT"}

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
        CheckConstraint("domain IN ('ASSET', 'CONSUMABLE', 'FOOD')", name="ck_items_domain"),
        CheckConstraint(
            "precision_level IN ('CONFIRMED', 'ESTIMATED', 'AVAILABLE_ONLY', 'UNCONFIRMED')",
            name="ck_items_precision_level",
        ),
        Index("idx_items_space_domain", "space_id", "domain"),
    )
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    container_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("containers.id"), nullable=False, index=True)
    
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    domain: Mapped[str] = mapped_column(String(20), nullable=False, default="ASSET", server_default="ASSET")
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"), nullable=True, index=True
    )
    precision_level: Mapped[str] = mapped_column(
        String(20), nullable=False, default="CONFIRMED", server_default="CONFIRMED"
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("1.00"))
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    status: Mapped[str] = mapped_column(String(30), default="AVAILABLE")
    
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Merk: Kolonnen i DB heter 'metadata', men vi kaller egenskapen 'item_metadata' i Python for å unngå konflikt med SQLAlchemy Base.metadata
    item_metadata: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    template: Mapped["ItemTemplate | None"] = relationship("ItemTemplate", foreign_keys=[template_id])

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
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("Item quantity cannot be negative")
            return dec_val
        return value

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ITEM_STATUSES:
                raise ValueError(f"Invalid item status '{value}'. Allowed: {sorted(VALID_ITEM_STATUSES)}")
            return val
        return value

    @validates("domain")
    def validate_domain(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ITEM_DOMAINS:
                raise ValueError(f"Invalid item domain '{value}'. Allowed: {sorted(VALID_ITEM_DOMAINS)}")
            return val
        return "ASSET"

    @validates("precision_level")
    def validate_precision_level(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_PRECISION_LEVELS:
                raise ValueError(
                    f"Invalid item precision_level '{value}'. Allowed: {sorted(VALID_PRECISION_LEVELS)}"
                )
            return val
        return "CONFIRMED"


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
        CheckConstraint(
            "resource_id IS NOT NULL OR template_id IS NOT NULL OR ingredient_key IS NOT NULL",
            name="ck_task_res_req_target_present",
        ),
        Index("idx_task_resource_req_space", "space_id", "task_def_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    task_def_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), nullable=True, index=True)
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


# ---------------------------------------------------------------------------
# Procurement & Restock Models (EPIC 3: PRP-CAP-005 & PRP-CAP-032)
# ---------------------------------------------------------------------------


class ShoppingTrip(Base):
    __tablename__ = "shopping_trips"
    __table_args__ = (
        CheckConstraint(
            "total_actual_price IS NULL OR total_actual_price >= 0",
            name="ck_shopping_trip_total_non_negative",
        ),
        Index("idx_shopping_trips_space_completed", "space_id", "completed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    store_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    total_actual_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="NOK")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    items: Mapped[list["ProcurementItem"]] = relationship("ProcurementItem", back_populates="trip")

    @validates("total_actual_price")
    def validate_total_actual_price(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("total_actual_price cannot be negative")
            return dec_val
        return value

    @validates("currency")
    def validate_currency(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if len(val) != 3:
                raise ValueError("currency must be a 3-letter ISO code")
            return val
        return "NOK"


class ProcurementItem(Base):
    __tablename__ = "procurement_items"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_procurement_quantity_non_negative"),
        CheckConstraint(
            "estimated_price IS NULL OR estimated_price >= 0",
            name="ck_procurement_est_price_non_negative",
        ),
        CheckConstraint(
            "actual_price IS NULL OR actual_price >= 0",
            name="ck_procurement_act_price_non_negative",
        ),
        CheckConstraint(
            "status IN ('SUGGESTED', 'PLANNED', 'IN_CART', 'PURCHASED', 'RECEIVED', 'CANCELLED')",
            name="ck_procurement_status",
        ),
        CheckConstraint(
            "source IN ('MANUAL', 'TASK_RESTOCK', 'LOW_STOCK', 'MEAL_PLAN')",
            name="ck_procurement_source",
        ),
        CheckConstraint(
            "domain IS NULL OR domain IN ('ASSET', 'CONSUMABLE', 'FOOD')",
            name="ck_procurement_domain",
        ),
        Index("idx_procurement_space_status", "space_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PLANNED")
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="MANUAL")
    domain: Mapped[str | None] = mapped_column(String(20), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1.00"))
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)

    linked_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"), nullable=True, index=True
    )
    preferred_container_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("containers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_task_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_instances.id", ondelete="SET NULL"), nullable=True
    )
    trip_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("shopping_trips.id", ondelete="SET NULL"), nullable=True, index=True
    )

    estimated_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    actual_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="NOK")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    purchased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    linked_item: Mapped["Item | None"] = relationship("Item", foreign_keys=[linked_item_id])
    template: Mapped["ItemTemplate | None"] = relationship("ItemTemplate", foreign_keys=[template_id])
    preferred_container: Mapped["Container | None"] = relationship("Container", foreign_keys=[preferred_container_id])
    trip: Mapped["ShoppingTrip | None"] = relationship("ShoppingTrip", back_populates="items")

    @validates("domain")
    def validate_domain(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_ITEM_DOMAINS:
                raise ValueError(f"Invalid procurement domain '{value}'. Allowed: {sorted(VALID_ITEM_DOMAINS)}")
            return val
        return None

    @validates("title")
    def validate_title(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Procurement title cannot be empty or whitespace only")
            return val
        return value

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_PROCUREMENT_STATUSES:
                raise ValueError(f"Invalid procurement status '{value}'. Allowed: {sorted(VALID_PROCUREMENT_STATUSES)}")
            return val
        return value

    @validates("source")
    def validate_source(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_PROCUREMENT_SOURCES:
                raise ValueError(f"Invalid procurement source '{value}'. Allowed: {sorted(VALID_PROCUREMENT_SOURCES)}")
            return val
        return value

    @validates("quantity")
    def validate_quantity(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("Procurement quantity cannot be negative")
            return dec_val
        return value

    @validates("estimated_price", "actual_price")
    def validate_prices(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError(f"{key} cannot be negative")
            return dec_val
        return value

    @validates("currency")
    def validate_currency(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if len(val) != 3:
                raise ValueError("currency must be a 3-letter ISO code")
            return val
        return "NOK"


# ---------------------------------------------------------------------------
# Item Templates / Blueprints (PRP-CAP-021 — Harmonized for EPIC 4)
# ---------------------------------------------------------------------------


class ItemTemplate(Base):
    __tablename__ = "item_templates"
    __table_args__ = (
        UniqueConstraint("space_id", "name", name="uq_space_item_template_name"),
        CheckConstraint("default_quantity >= 0", name="ck_item_template_qty_non_negative"),
        CheckConstraint(
            "domain IN ('ASSET', 'CONSUMABLE', 'FOOD')",
            name="ck_item_template_domain",
        ),
        Index("idx_item_templates_space_domain", "space_id", "domain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    domain: Mapped[str] = mapped_column(String(20), nullable=False, default="ASSET")
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)

    default_quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1.00"))
    default_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    default_tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    default_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    preferred_container_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("containers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    preferred_container: Mapped["Container | None"] = relationship("Container", foreign_keys=[preferred_container_id])

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Template name cannot be empty or whitespace only")
            return val
        return value

    @validates("domain")
    def validate_domain(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_TEMPLATE_DOMAINS:
                raise ValueError(f"Invalid template domain '{value}'. Allowed: {sorted(VALID_TEMPLATE_DOMAINS)}")
            return val
        return "ASSET"

    @validates("default_quantity")
    def validate_default_quantity(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val < 0:
                raise ValueError("Template default_quantity cannot be negative")
            return dec_val
        return value


# ---------------------------------------------------------------------------
# Recipes & Meal Planning MVP (EPIC 5 — PRP-CAP-034)
# ---------------------------------------------------------------------------


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        CheckConstraint("base_servings >= 1 AND base_servings <= 50", name="ck_recipes_base_servings"),
        CheckConstraint("prep_minutes >= 1", name="ck_recipes_prep_minutes"),
        CheckConstraint(
            "knowledge_status IN ('DRAFT', 'VERIFIED')",
            name="ck_recipes_knowledge_status",
        ),
        CheckConstraint("times_cooked >= 0", name="ck_recipes_times_cooked"),
        Index("idx_recipes_space_archived", "space_id", "is_archived", "title"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)

    base_servings: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    steps: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    equipment_notes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    experience_notes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    knowledge_status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")

    linked_task_def_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task_definitions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    times_cooked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_cooked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        "RecipeIngredient",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeIngredient.sort_order",
    )
    linked_task_def: Mapped["TaskDefinition | None"] = relationship(
        "TaskDefinition", foreign_keys=[linked_task_def_id]
    )

    @validates("title")
    def validate_title(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Recipe title cannot be empty or whitespace only")
            return val
        return value

    @validates("knowledge_status")
    def validate_knowledge_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_KNOWLEDGE_STATUSES:
                raise ValueError(f"Invalid knowledge_status '{value}'. Allowed: {sorted(VALID_KNOWLEDGE_STATUSES)}")
            return val
        return "DRAFT"

    @validates("base_servings")
    def validate_base_servings(self, key, value):
        if value is not None and not (1 <= int(value) <= 50):
            raise ValueError("base_servings must be between 1 and 50")
        return value

    @validates("prep_minutes")
    def validate_prep_minutes(self, key, value):
        if value is not None and int(value) < 1:
            raise ValueError("prep_minutes must be >= 1")
        return value


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_recipe_ing_qty_positive"),
        Index("idx_recipe_ing_space_recipe", "space_id", "recipe_id", "sort_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    ingredient_key: Mapped[str] = mapped_column(String(100), nullable=False)
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"), nullable=True, index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1.00"))
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="pcs")
    is_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    substitute_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    recipe: Mapped["Recipe"] = relationship("Recipe", back_populates="ingredients")
    template: Mapped["ItemTemplate | None"] = relationship("ItemTemplate", foreign_keys=[template_id])

    @validates("name")
    def validate_name(self, key, value):
        if value is not None:
            val = value.strip()
            if not val:
                raise ValueError("Ingredient name cannot be empty or whitespace only")
            return val
        return value

    @validates("ingredient_key")
    def validate_ingredient_key(self, key, value):
        if value is not None:
            val = value.strip().lower()
            if not val:
                raise ValueError("ingredient_key cannot be empty")
            return val
        return value

    @validates("quantity")
    def validate_quantity(self, key, value):
        if value is not None:
            dec_val = Decimal(str(value))
            if dec_val <= 0:
                raise ValueError("Ingredient quantity must be greater than zero")
            return dec_val
        return value


class MealPlanEntry(Base):
    __tablename__ = "meal_plan_entries"
    __table_args__ = (
        CheckConstraint(
            "meal_slot IN ('BREAKFAST', 'LUNCH', 'DINNER', 'OTHER')",
            name="ck_meal_plan_slot",
        ),
        CheckConstraint("servings >= 1 AND servings <= 50", name="ck_meal_plan_servings"),
        CheckConstraint(
            "status IN ('PLANNED', 'COOKED', 'SKIPPED')",
            name="ck_meal_plan_status",
        ),
        CheckConstraint(
            "recipe_id IS NOT NULL OR custom_title IS NOT NULL",
            name="ck_meal_plan_target_present",
        ),
        Index("idx_meal_plan_space_date", "space_id", "planned_date", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    planned_date: Mapped[str] = mapped_column(String(10), nullable=False)
    meal_slot: Mapped[str] = mapped_column(String(20), nullable=False, default="DINNER")
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    custom_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    servings: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PLANNED")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cooked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    recipe: Mapped["Recipe | None"] = relationship("Recipe", foreign_keys=[recipe_id])

    @validates("meal_slot")
    def validate_meal_slot(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_MEAL_SLOTS:
                raise ValueError(f"Invalid meal_slot '{value}'. Allowed: {sorted(VALID_MEAL_SLOTS)}")
            return val
        return "DINNER"

    @validates("status")
    def validate_status(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_MEAL_PLAN_STATUSES:
                raise ValueError(f"Invalid meal plan status '{value}'. Allowed: {sorted(VALID_MEAL_PLAN_STATUSES)}")
            return val
        return "PLANNED"

    @validates("servings")
    def validate_servings(self, key, value):
        if value is not None and not (1 <= int(value) <= 50):
            raise ValueError("servings must be between 1 and 50")
        return value


# ---------------------------------------------------------------------------
# Space-Isolated Media Attachments (EPIC UX-2 — PRP-CAP-023B)
# ---------------------------------------------------------------------------


class MediaAttachment(Base):
    __tablename__ = "media_attachments"
    __table_args__ = (
        CheckConstraint("media_kind IN ('IMAGE', 'DOCUMENT')", name="ck_media_attachments_kind"),
        CheckConstraint("byte_size >= 0", name="ck_media_attachments_size_non_negative"),
        CheckConstraint(
            "item_id IS NOT NULL OR container_id IS NOT NULL OR recipe_id IS NOT NULL",
            name="ck_media_attachments_target_present",
        ),
        Index("idx_media_space_item", "space_id", "item_id", "created_at"),
        Index("idx_media_space_container", "space_id", "container_id", "created_at"),
        Index("idx_media_space_recipe", "space_id", "recipe_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("spaces.id"), nullable=False, index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), nullable=True, index=True
    )
    container_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("containers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), nullable=True, index=True
    )

    media_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="IMAGE")
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False, default="image/webp")
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    storage_relpath: Mapped[str] = mapped_column(String(500), nullable=False)
    thumb_relpath: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    @validates("media_kind")
    def validate_media_kind(self, key, value):
        if value is not None:
            val = value.strip().upper()
            if val not in VALID_MEDIA_KINDS:
                raise ValueError(f"Invalid media_kind '{value}'. Allowed: {sorted(VALID_MEDIA_KINDS)}")
            return val
        return "IMAGE"

