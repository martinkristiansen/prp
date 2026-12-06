"""
Idempotent Household & Laundry Task Catalog Seed Script (WP-5).

Usage:
    python scripts/seed_tasks.py [--space-id UUID] [--no-instances]
"""

import argparse
import os
import sys
import uuid
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.orm import Session

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

load_dotenv()

from app.database import get_engine
from app.models import Base, Space, SpaceMembership
from app.services.task_seed_service import seed_household_tasks


def main() -> None:
    parser = argparse.ArgumentParser(description="Idempotently seed PRP household task catalog.")
    parser.add_argument(
        "--space-id",
        default=os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111"),
        help="Target Space UUID to seed tasks into.",
    )
    parser.add_argument(
        "--no-instances",
        action="store_true",
        help="Seed only definitions/rules without creating initial OPEN instances.",
    )
    args = parser.parse_args()

    target_space_id = uuid.UUID(args.space_id)
    engine = get_engine()
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        space = session.execute(select(Space).where(Space.id == target_space_id)).scalar_one_or_none()
        if not space:
            raise SystemExit(f"Space '{target_space_id}' not found. Run database bootstrap first.")

        actor = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.space_id == target_space_id,
                SpaceMembership.status == "ACTIVE",
            )
        ).scalars().first()
        stats = seed_household_tasks(
            session=session,
            space_id=target_space_id,
            actor_id=actor.id if actor else None,
            spawn_initial_instances=not args.no_instances,
        )
        session.commit()
        print(f"Seeded household tasks for Space {target_space_id}: {stats}")


if __name__ == "__main__":
    main()
