import os
import sys
import uuid
from pathlib import Path
from typing import Generator
import pytest
from flask import Flask
from flask.testing import FlaskClient

# Mark testing mode in environment before any app imports
os.environ["TESTING"] = "true"

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine, event as sa_event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.database_safety import validate_safe_test_url, is_safe_test_engine

@compiles(UUID, "sqlite")
def compile_uuid_sqlite(type_, compiler, **kw):
    return "TEXT"

@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(type_, compiler, **kw):
    return "TEXT"


def get_test_engine():
    """
    Creates an engine for tests.
    FAIL-CLOSED:
    - Never falls back to DATABASE_URL.
    - If TEST_DATABASE_URL is set, validates that it is strictly an isolated test database
      and verifies connectivity. If unreachable, fails fast (no silent fallback).
    - If TEST_DATABASE_URL is not set, safely uses an isolated in-memory SQLite database (sqlite://).
    """
    test_url = os.getenv("TEST_DATABASE_URL")

    if test_url:
        validate_safe_test_url(test_url)
        try:
            pg_engine = create_engine(test_url)
            with pg_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return pg_engine
        except Exception as exc:
            raise RuntimeError(
                f"FATAL: Explicitly configured TEST_DATABASE_URL '{test_url}' could not be reached: {exc}. "
                "Refusing to silently switch databases."
            ) from exc

    # Default safe isolated disposable alternative: in-memory SQLite with StaticPool + strict FK enforcement
    sqlite_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @sa_event.listens_for(sqlite_engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return sqlite_engine


test_engine = get_test_engine()
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# Configure app database module to use test engine
import app.database
from app import create_app
from app.models import (
    Base,
    Space,
    Role,
    SpaceMembership,
    UserAccount,
    MemberProfile,
    Container,
    Item,
    Event,
    TaskDefinition,
    TaskResourceRequirement,
    RecurrenceRule,
    TaskFollowUpRule,
    TaskInstance,
    RewardLedger,
    ShoppingTrip,
    ProcurementItem,
    ItemTemplate,
)

app.database.engine = test_engine
app.database.SessionLocal = TestingSessionLocal


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    """
    Creates database schema and attaches the event immutability trigger.
    Guarded by is_safe_test_engine.
    """
    if not is_safe_test_engine(test_engine):
        raise RuntimeError(
            f"FATAL SAFETY REFUSAL: Refusing to create_all on non-test database: {test_engine.url}"
        )

    Base.metadata.create_all(test_engine)

    # Attach event immutability trigger based on dialect
    if test_engine.dialect.name == "postgresql":
        with test_engine.connect() as conn:
            conn.execute(text("""
                CREATE OR REPLACE FUNCTION prevent_event_modification()
                RETURNS TRIGGER AS $$
                BEGIN
                    RAISE EXCEPTION 'PRP Invariant Violation: Events are append-only. UPDATE and DELETE are strictly forbidden.';
                END;
                $$ LANGUAGE plpgsql;
            """))
            conn.execute(text("""
                DROP TRIGGER IF EXISTS prevent_event_update_delete ON events;
                CREATE TRIGGER prevent_event_update_delete
                BEFORE UPDATE OR DELETE ON events
                FOR EACH ROW EXECUTE FUNCTION prevent_event_modification();
            """))
            conn.execute(text("""
                DROP TRIGGER IF EXISTS prevent_event_truncate ON events;
                CREATE TRIGGER prevent_event_truncate
                BEFORE TRUNCATE ON events
                FOR EACH STATEMENT EXECUTE FUNCTION prevent_event_modification();
            """))
            conn.execute(text("""
                CREATE OR REPLACE FUNCTION prevent_reward_ledger_modification()
                RETURNS TRIGGER AS $$
                BEGIN
                    RAISE EXCEPTION 'PRP Invariant Violation: RewardLedger is append-only. UPDATE and DELETE are strictly forbidden.';
                END;
                $$ LANGUAGE plpgsql;
            """))
            conn.execute(text("""
                DROP TRIGGER IF EXISTS prevent_reward_ledger_update_delete ON reward_ledger;
                CREATE TRIGGER prevent_reward_ledger_update_delete
                BEFORE UPDATE OR DELETE ON reward_ledger
                FOR EACH ROW EXECUTE FUNCTION prevent_reward_ledger_modification();
            """))
            conn.execute(text("""
                DROP TRIGGER IF EXISTS prevent_reward_ledger_truncate ON reward_ledger;
                CREATE TRIGGER prevent_reward_ledger_truncate
                BEFORE TRUNCATE ON reward_ledger
                FOR EACH STATEMENT EXECUTE FUNCTION prevent_reward_ledger_modification();
            """))
            conn.commit()
    elif test_engine.dialect.name == "sqlite":
        with test_engine.connect() as conn:
            conn.execute(text("""
                CREATE TRIGGER IF NOT EXISTS prevent_event_update
                BEFORE UPDATE ON events
                BEGIN
                    SELECT RAISE(ABORT, 'PRP Invariant Violation: Events are append-only. UPDATE and DELETE are strictly forbidden.');
                END;
            """))
            conn.execute(text("""
                CREATE TRIGGER IF NOT EXISTS prevent_event_delete
                BEFORE DELETE ON events
                BEGIN
                    SELECT RAISE(ABORT, 'PRP Invariant Violation: Events are append-only. UPDATE and DELETE are strictly forbidden.');
                END;
            """))
            conn.execute(text("""
                CREATE TRIGGER IF NOT EXISTS prevent_reward_ledger_update
                BEFORE UPDATE ON reward_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'PRP Invariant Violation: RewardLedger is append-only. UPDATE and DELETE are strictly forbidden.');
                END;
            """))
            conn.execute(text("""
                CREATE TRIGGER IF NOT EXISTS prevent_reward_ledger_delete
                BEFORE DELETE ON reward_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'PRP Invariant Violation: RewardLedger is append-only. UPDATE and DELETE are strictly forbidden.');
                END;
            """))
            conn.commit()

    yield

    if not is_safe_test_engine(test_engine):
        raise RuntimeError(
            f"FATAL SAFETY REFUSAL: Refusing to drop_all on non-test database: {test_engine.url}"
        )

    Base.metadata.drop_all(test_engine)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """
    Provides a transactional database session for tests.
    Cleans up entities created during the test.
    """
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        if not is_safe_test_engine(test_engine):
            raise RuntimeError(
                f"FATAL SAFETY REFUSAL: Refusing to clean tables on non-test database: {test_engine.url}"
            )
        # Clean data between test runs while keeping schema & triggers.
        # For SQLite, temporarily pause FK checks ONLY during table-truncation teardown
        # (self-referential tables like containers/task_instances) and immediately re-enable ON.
        if test_engine.dialect.name == "sqlite":
            session.execute(text("PRAGMA foreign_keys=OFF"))
        try:
            for table in reversed(Base.metadata.sorted_tables):
                if table.name == "events":
                    # Events cannot be deleted directly due to trigger; in SQLite or PG, disable trigger or drop
                    if test_engine.dialect.name == "sqlite":
                        with test_engine.connect() as conn:
                            conn.execute(text("DROP TRIGGER IF EXISTS prevent_event_delete"))
                            conn.execute(table.delete())
                            conn.execute(text("""
                                CREATE TRIGGER IF NOT EXISTS prevent_event_delete
                                BEFORE DELETE ON events
                                BEGIN
                                    SELECT RAISE(ABORT, 'PRP Invariant Violation: Events are append-only. UPDATE and DELETE are strictly forbidden.');
                                END;
                            """))
                            conn.commit()
                    else:
                        session.execute(text("ALTER TABLE events DISABLE TRIGGER prevent_event_update_delete"))
                        session.execute(table.delete())
                        session.execute(text("ALTER TABLE events ENABLE TRIGGER prevent_event_update_delete"))
                elif table.name == "reward_ledger":
                    # RewardLedger is append-only via DB triggers; temporarily bypass only during test cleanup
                    if test_engine.dialect.name == "sqlite":
                        with test_engine.connect() as conn:
                            conn.execute(text("DROP TRIGGER IF EXISTS prevent_reward_ledger_delete"))
                            conn.execute(table.delete())
                            conn.execute(text("""
                                CREATE TRIGGER IF NOT EXISTS prevent_reward_ledger_delete
                                BEFORE DELETE ON reward_ledger
                                BEGIN
                                    SELECT RAISE(ABORT, 'PRP Invariant Violation: RewardLedger is append-only. UPDATE and DELETE are strictly forbidden.');
                                END;
                            """))
                            conn.commit()
                    else:
                        session.execute(
                            text("ALTER TABLE reward_ledger DISABLE TRIGGER prevent_reward_ledger_update_delete")
                        )
                        session.execute(table.delete())
                        session.execute(
                            text("ALTER TABLE reward_ledger ENABLE TRIGGER prevent_reward_ledger_update_delete")
                        )
                else:
                    session.execute(table.delete())
            session.commit()
        finally:
            if test_engine.dialect.name == "sqlite":
                session.execute(text("PRAGMA foreign_keys=ON"))
            session.close()


@pytest.fixture
def app_instance() -> Flask:
    """
    Creates test Flask application instance.
    """
    app = create_app({"TESTING": True})
    return app


@pytest.fixture
def client(app_instance: Flask) -> FlaskClient:
    """
    Provides Flask test client.
    """
    return app_instance.test_client()


@pytest.fixture
def sample_space(db_session: Session) -> Space:
    """
    Creates a sample Space.
    """
    space = Space(id=uuid.uuid4(), name="Primary Space")
    db_session.add(space)
    db_session.commit()
    return space


os.environ["PRP_PROXY_SECRET"] = "test-proxy-secret-xyz"
os.environ["PRP_AUTH_MODE"] = "proxy"


@pytest.fixture
def sample_user(db_session: Session, sample_space: Space) -> SpaceMembership:
    """
    Creates a sample OWNER Role, UserAccount, SpaceMembership, and MemberProfile inside sample_space.
    """
    from app.services.identity_service import create_membership_with_identity

    role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="OWNER")
    db_session.add(role)
    db_session.flush()
    _acct, membership, _prof = create_membership_with_identity(
        session=db_session,
        space_id=sample_space.id,
        role_id=role.id,
        subject_id="sub-testuser",
        email="testuser@example.com",
        display_name="Testuser",
    )
    db_session.commit()
    return membership


@pytest.fixture
def auth_headers(sample_user: SpaceMembership) -> dict[str, str]:
    """
    Returns headers for authenticating as sample_user via verified proxy headers.
    """
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(sample_user.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
