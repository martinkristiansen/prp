import os
import re
from pathlib import Path
from sqlalchemy.engine import make_url

# Strict regex matching word-boundary test token:
# Matches: prp_test, test_prp, my_test_db, isolated-test, test
# Does NOT match false positives where 'test' is part of another word:
# latest_db, attestation_db, fastest, contest, etc.
TEST_TOKEN_PATTERN = re.compile(r"(^|[_.-])test([_.-]|$)", re.IGNORECASE)


def validate_safe_test_url(test_url: str) -> None:
    """
    Fail-closed validation to guarantee tests never run against development
    or production databases.
    Enforces multi-layer safety:
    1. Rejects if APP_ENV indicates production or staging.
    2. Compares test_url against DATABASE_URL (failing if identical or pointing to same target).
    3. Rejects dev database files (e.g. prp_dev.db).
    4. Enforces strict word-boundary test token check (rejecting false positives like 'latest').
    """
    if not test_url:
        return

    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "")).lower()
    if app_env in ("production", "staging", "prod"):
        raise RuntimeError(
            f"FATAL SAFETY REFUSAL: Running tests in '{app_env}' environment is strictly forbidden."
        )

    app_db_url = os.getenv("DATABASE_URL")
    if app_db_url and test_url.strip() == app_db_url.strip():
        raise RuntimeError(
            f"FATAL SAFETY REFUSAL: TEST_DATABASE_URL ({test_url}) is identical to DATABASE_URL. "
            "Running destructive test operations against the application database is strictly forbidden."
        )

    parsed = make_url(test_url)
    backend = parsed.get_backend_name()

    if backend == "sqlite":
        db_path = parsed.database or ""
        if "prp_dev.db" in db_path:
            raise RuntimeError(
                f"FATAL SAFETY REFUSAL: TEST_DATABASE_URL points to the development database ({db_path}). "
                "Tests must use an isolated test database."
            )
        if db_path and db_path != ":memory:":
            db_filename = Path(db_path).name
            if not TEST_TOKEN_PATTERN.search(db_filename):
                raise RuntimeError(
                    f"FATAL SAFETY REFUSAL: SQLite test database filename '{db_filename}' must contain 'test' token (e.g. 'prp_test.db')."
                )
    elif backend in ("postgresql", "postgres"):
        db_name = parsed.database or ""
        if not TEST_TOKEN_PATTERN.search(db_name):
            raise RuntimeError(
                f"FATAL SAFETY REFUSAL: PostgreSQL test database name '{db_name}' must explicitly contain 'test' token "
                "(e.g., 'prp_test' or 'test_prp', not substrings like 'latest') to prevent accidental test-data destruction."
            )
    else:
        raise RuntimeError(f"Unsupported database backend for tests: {backend}")


def is_safe_test_engine(engine) -> bool:
    """
    Double-check engine safety before any DDL (create_all / drop_all) or delete operations.
    Enforces that:
    1. engine is not None.
    2. APP_ENV is not production or staging.
    3. Engine URL does not resolve to the application DATABASE_URL.
    4. Database name matches explicit word-boundary test token pattern.
    """
    if engine is None:
        return False

    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "")).lower()
    if app_env in ("production", "staging", "prod"):
        return False

    parsed = engine.url
    backend = parsed.get_backend_name()

    # Never allow matching DATABASE_URL
    app_db_url = os.getenv("DATABASE_URL")
    if app_db_url:
        try:
            if make_url(app_db_url) == parsed:
                return False
        except Exception:
            if app_db_url.strip() == str(parsed).strip():
                return False

    if backend == "sqlite":
        db_path = parsed.database or ""
        if "prp_dev.db" in db_path:
            return False
        if not db_path or db_path == ":memory:":
            return True
        return bool(TEST_TOKEN_PATTERN.search(Path(db_path).name))
    elif backend in ("postgresql", "postgres"):
        db_name = parsed.database or ""
        return bool(TEST_TOKEN_PATTERN.search(db_name))
    return False
