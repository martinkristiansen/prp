import uuid
from datetime import datetime
from sqlalchemy import ForeignKeyConstraint, Index, String, event as sa_event, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, SpaceScopedMixin


class Event(SpaceScopedMixin, Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_space_id_timestamp", "space_id", "timestamp"),
        ForeignKeyConstraint(
            ["space_id", "actor_id"],
            ["space_memberships.space_id", "space_memberships.id"],
            name="fk_events_space_actor",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


@sa_event.listens_for(Event, "before_update")
def _prevent_event_orm_update(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: Events are append-only. UPDATE is strictly forbidden.")


@sa_event.listens_for(Event, "before_delete")
def _prevent_event_orm_delete(mapper, connection, target):
    raise RuntimeError("PRP Invariant Violation: Events are append-only. DELETE is strictly forbidden.")
