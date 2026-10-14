"""
Production Database Bootstrap Script for Personal Resource Planner (PRP)

Executes safe, explicit, idempotent initialization of the initial Space,
standard roles (OWNER, MEMBER, VIEWER), and verified OWNER identity on a clean
PostgreSQL database following Alembic schema migrations.

Usage:
    python scripts/bootstrap_prod.py [--subject SUBJECT_ID] [--email EMAIL] [--space-name NAME]

Requirements:
    - Target database MUST be PostgreSQL.
    - An explicit provider-issued subject identifier is MANDATORY.
    - Ownership is NEVER granted based on an unverified email address alone.
"""

import argparse
import os
import sys
import uuid
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import bootstrap_production_database


def main():
    parser = argparse.ArgumentParser(
        description="Bootstrap clean production PostgreSQL database for PRP."
    )
    parser.add_argument(
        "--subject",
        "--admin-subject",
        dest="admin_subject",
        default=os.getenv("INITIAL_ADMIN_SUBJECT"),
        help="Verified provider-issued stable subject identifier for initial OWNER (required).",
    )
    parser.add_argument(
        "--email",
        "--admin-email",
        dest="admin_email",
        default=os.getenv("INITIAL_ADMIN_EMAIL"),
        help="Verified email address for initial OWNER (optional, defaults to <subject>@prp.local).",
    )
    parser.add_argument(
        "--name",
        "--admin-name",
        dest="admin_name",
        default=None,
        help="Display name for initial OWNER (optional).",
    )
    parser.add_argument(
        "--space-name",
        "--space",
        dest="space_name",
        default=os.getenv("INITIAL_SPACE_NAME", "Primary Workshop"),
        help="Name of the initial Space (default: 'Primary Workshop').",
    )
    parser.add_argument(
        "--space-id",
        dest="space_id",
        default=os.getenv("DEFAULT_SPACE_ID"),
        help="Explicit UUID for the initial Space (optional).",
    )
    parser.add_argument(
        "--db-url",
        dest="db_url",
        default=os.getenv("DATABASE_URL"),
        help="PostgreSQL connection string (defaults to DATABASE_URL environment variable).",
    )

    args = parser.parse_args()

    # 1. Enforce PostgreSQL
    db_url = args.db_url
    if not db_url:
        print("[PRP Bootstrap Error] DATABASE_URL must be specified via argument or environment variable.", file=sys.stderr)
        sys.exit(1)

    parsed = make_url(db_url)
    backend = parsed.get_backend_name()
    if backend not in ("postgresql", "postgres"):
        print(
            f"[PRP Bootstrap Security Error] Production bootstrap strictly requires a PostgreSQL database. "
            f"Configured backend '{backend}' is forbidden.",
            file=sys.stderr,
        )
        sys.exit(1)

    # 2. Enforce verified subject identifier
    subject = (args.admin_subject or "").strip()
    if not subject:
        print(
            "[PRP Bootstrap Security Error] A verified, provider-issued subject identifier (--subject or INITIAL_ADMIN_SUBJECT) "
            "is strictly required. Ownership is NEVER granted based on an unverified email address alone.",
            file=sys.stderr,
        )
        sys.exit(1)

    # 3. Resolve optional space UUID
    space_uuid = None
    if args.space_id:
        try:
            space_uuid = uuid.UUID(args.space_id.strip())
        except ValueError:
            print(f"[PRP Bootstrap Error] Invalid space_id UUID format: '{args.space_id}'", file=sys.stderr)
            sys.exit(1)

    # 4. Connect and bootstrap
    try:
        engine = create_engine(db_url, echo=False)
        result = bootstrap_production_database(
            engine=engine,
            admin_subject=subject,
            admin_email=args.admin_email,
            space_id=space_uuid,
            space_name=args.space_name,
        )
        print("[PRP Bootstrap Success] Production database bootstrap completed idempotently:")
        for k, v in result.items():
            print(f"  {k}: {v}")
    except Exception as exc:
        print(f"[PRP Bootstrap Fatal] Execution failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
