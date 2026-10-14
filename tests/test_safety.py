import os
import pytest
from unittest.mock import patch
from sqlalchemy import create_engine
from app.database_safety import validate_safe_test_url, is_safe_test_engine
import app.database


def test_safety_rejects_identical_test_and_app_database_url():
    """
    Ensure fail-closed rejection when TEST_DATABASE_URL is set to the same URL as DATABASE_URL.
    """
    with patch.dict(os.environ, {"DATABASE_URL": "postgresql+psycopg2://user:pass@localhost:5432/prp_test"}):
        with pytest.raises(RuntimeError, match="is identical to DATABASE_URL"):
            validate_safe_test_url("postgresql+psycopg2://user:pass@localhost:5432/prp_test")


def test_safety_rejects_dev_sqlite_database():
    """
    Ensure fail-closed rejection if TEST_DATABASE_URL points to the development SQLite database.
    """
    with pytest.raises(RuntimeError, match="identical to DATABASE_URL|points to the development database"):
        validate_safe_test_url("sqlite:///prp_dev.db")


def test_safety_rejects_sqlite_file_without_test_in_name():
    """
    Ensure fail-closed rejection if SQLite test file does not contain 'test' in its filename.
    """
    with pytest.raises(RuntimeError, match="must contain 'test'"):
        validate_safe_test_url("sqlite:///production_backup.db")


def test_safety_rejects_postgres_database_without_test_in_name():
    """
    Ensure fail-closed rejection if PostgreSQL database name does not contain 'test'.
    """
    with pytest.raises(RuntimeError, match="must explicitly contain 'test'"):
        validate_safe_test_url("postgresql+psycopg2://postgres:postgres@localhost:5432/prp_db")


def test_safety_permits_isolated_test_databases():
    """
    Ensure isolated in-memory and designated test databases pass validation.
    """
    # In-memory SQLite
    validate_safe_test_url("sqlite://")
    validate_safe_test_url("sqlite:///:memory:")

    # Designated SQLite test file
    validate_safe_test_url("sqlite:///isolated_test.db")

    # Designated PostgreSQL test database
    validate_safe_test_url("postgresql+psycopg2://postgres:postgres@localhost:5432/prp_test")
    validate_safe_test_url("postgresql+psycopg2://postgres:postgres@localhost:5432/my_test_db")


def test_is_safe_test_engine_validation():
    """
    Verify is_safe_test_engine correctly classifies safe vs unsafe engines.
    """
    # Safe in-memory
    safe_mem_engine = create_engine("sqlite://")
    assert is_safe_test_engine(safe_mem_engine) is True

    # Unsafe dev engine
    unsafe_dev_engine = create_engine("sqlite:///prp_dev.db")
    assert is_safe_test_engine(unsafe_dev_engine) is False

    # Unsafe prod engine
    unsafe_prod_engine = create_engine("postgresql+psycopg2://user:pass@localhost:5432/prp_production")
    assert is_safe_test_engine(unsafe_prod_engine) is False


def test_production_fails_fast_without_database_url():
    """
    Ensure production-like environments fail fast if DATABASE_URL is missing.
    """
    env_without_db = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "TESTING")}
    env_without_db["APP_ENV"] = "production"
    with patch.dict(os.environ, env_without_db, clear=True):
        with pytest.raises(RuntimeError, match="DATABASE_URL must be explicitly configured in 'production'"):
            app.database.init_engine()


def test_explicit_unreachable_database_fails_fast():
    """
    Ensure explicitly configured unreachable database fails fast rather than silently falling back.
    """
    with patch.dict(os.environ, {
        "APP_ENV": "development",
        "DATABASE_URL": "postgresql+psycopg2://bad_user:bad_pass@127.0.0.1:5432/nonexistent_db",
        "TESTING": ""
    }):
        with pytest.raises(RuntimeError, match="unreachable|connection failed"):
            app.database.init_engine()
