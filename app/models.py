import uuid
from datetime import datetime
from sqlalchemy import String, Text, Numeric, ForeignKey, UniqueConstraint, CheckConstraint, Index, func, event as sa_event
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