# PRP System Architecture & Rules

## Invariants
1. Space Isolation: Every table MUST contain `space_id`. Cross-space queries are strictly forbidden.
2. Event Immutability: The `events` table is append-only. NEVER emit UPDATE or DELETE queries for events.
3. Event Emission: Every state-changing operation MUST emit an event to `events`.
4. Auth & Identity: Identity is provided via proxy headers (`Remote-User`). Internal operations use space-scoped authorization.

## Tech Stack
- Python 3.12+
- Flask + SQLAlchemy 2.0 (Mapped / mapped_column)
- Alembic for migrations
- Pydantic v2 for payload validation