"""
Administrative Space Ownership Transfer Utility for Personal Resource Planner (PRP)

Provides an explicit, reviewed, audited administrative process to transfer ownership
of an existing Space from the current owner to a new verified provider-issued subject.

Requirements:
- Target Space must exist.
- Current owner's subject identifier is verified before any role changes.
- Atomically demotes previous owner to MEMBER and promotes new owner to OWNER.
- Emits an append-only, immutable audit event ('SPACE_OWNERSHIP_TRANSFERRED').

Usage:
    python scripts/transfer_ownership.py \
        --space-id <SPACE_UUID> \
        --current-owner-subject <CURRENT_SUBJECT> \
        --new-owner-subject <NEW_SUBJECT> \
        [--new-owner-email <EMAIL>] \
        [--reason <REASON>] \
        [--dry-run]
"""

import argparse
import os
import sys
import uuid
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.authorization import is_membership_expired, is_membership_guest
from app.models import MemberProfile, Space, Role, SpaceMembership, UserAccount
from app.database import transfer_space_ownership
from app.services.identity_service import get_configured_identity_provider


def main():
    parser = argparse.ArgumentParser(
        description="Explicit, audited administrative Space ownership transfer for PRP."
    )
    parser.add_argument(
        "--space-id",
        required=True,
        help="UUID of the Space whose ownership is being transferred.",
    )
    parser.add_argument(
        "--current-owner-subject",
        required=True,
        help="Verified provider-issued subject identifier of current OWNER.",
    )
    parser.add_argument(
        "--new-owner-subject",
        required=True,
        help="Verified provider-issued subject identifier of the new OWNER.",
    )
    parser.add_argument(
        "--new-owner-email",
        default=None,
        help="Email address for the new OWNER (optional).",
    )
    parser.add_argument(
        "--reason",
        default="Administrative ownership transfer",
        help="Auditable justification / change ticket for the ownership change.",
    )
    parser.add_argument(
        "--admin-actor-subject",
        default=None,
        help="Subject identifier of the admin performing the transfer (optional).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview ownership change without modifying the database.",
    )
    parser.add_argument(
        "--db-url",
        default=os.getenv("DATABASE_URL"),
        help="Database connection URL (defaults to DATABASE_URL environment variable).",
    )

    args = parser.parse_args()

    db_url = args.db_url
    if not db_url:
        print("[PRP Ownership Error] DATABASE_URL must be specified via argument or environment variable.", file=sys.stderr)
        sys.exit(1)

    try:
        space_uuid = uuid.UUID(args.space_id.strip())
    except ValueError:
        print(f"[PRP Ownership Error] Invalid space-id UUID format: '{args.space_id}'", file=sys.stderr)
        sys.exit(1)

    curr_sub = args.current_owner_subject.strip()
    new_sub = args.new_owner_subject.strip()

    if curr_sub == new_sub:
        print("[PRP Ownership Error] New owner subject must be different from current owner subject.", file=sys.stderr)
        sys.exit(1)

    engine = create_engine(db_url, echo=False)

    # If dry-run, validate without committing (enforce same target & provider invariants as live transfer — BUG-016)
    if args.dry_run:
        provider = get_configured_identity_provider()
        with Session(engine) as session:
            space = session.execute(select(Space).where(Space.id == space_uuid)).scalar_one_or_none()
            if not space:
                print(f"[PRP Ownership Error] Space '{space_uuid}' not found.", file=sys.stderr)
                sys.exit(1)

            owner_role = session.execute(select(Role).where(Role.space_id == space.id, Role.name == "OWNER")).scalar_one_or_none()
            if not owner_role:
                print(f"[PRP Ownership Error] No OWNER role configured for space '{space.name}'.", file=sys.stderr)
                sys.exit(1)

            current_owner = session.execute(
                select(SpaceMembership)
                .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
                .where(
                    SpaceMembership.space_id == space.id,
                    SpaceMembership.role_id == owner_role.id,
                    SpaceMembership.status == "ACTIVE",
                    UserAccount.identity_provider == provider,
                    UserAccount.subject_id == curr_sub,
                )
            ).scalar_one_or_none()

            if not current_owner:
                existing_owners = session.execute(
                    select(SpaceMembership)
                    .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
                    .where(
                        SpaceMembership.space_id == space.id,
                        SpaceMembership.role_id == owner_role.id,
                        SpaceMembership.status == "ACTIVE",
                        UserAccount.identity_provider == provider,
                    )
                ).scalars().all()
                owner_subs = [m.subject_id for m in existing_owners]
                print(
                    f"[PRP Ownership Security Error] Current owner verification failed. "
                    f"Active owner(s): {owner_subs}, provided: '{curr_sub}'",
                    file=sys.stderr,
                )
                sys.exit(1)

            target_account = session.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == provider,
                    UserAccount.subject_id == new_sub,
                )
            ).scalar_one_or_none()
            if target_account is not None and target_account.status != "ACTIVE":
                print(
                    f"[PRP Ownership Security Error] Cannot transfer ownership to {target_account.status} UserAccount '{new_sub}'.",
                    file=sys.stderr,
                )
                sys.exit(1)

            target_mem = session.execute(
                select(SpaceMembership)
                .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
                .where(
                    SpaceMembership.space_id == space.id,
                    UserAccount.identity_provider == provider,
                    UserAccount.subject_id == new_sub,
                )
            ).scalar_one_or_none()
            if target_mem is not None:
                if target_mem.status != "ACTIVE":
                    print(
                        f"[PRP Ownership Security Error] Cannot transfer ownership to {target_mem.status} SpaceMembership '{new_sub}'.",
                        file=sys.stderr,
                    )
                    sys.exit(1)
                linked_prof = session.execute(
                    select(MemberProfile).where(
                        MemberProfile.space_id == space.id,
                        MemberProfile.membership_id == target_mem.id,
                    )
                ).scalar_one_or_none()
                if is_membership_guest(target_mem, linked_prof) or is_membership_expired(target_mem, linked_prof):
                    print(
                        f"[PRP Ownership Security Error] Cannot transfer ownership to temporary or expired GUEST '{new_sub}'.",
                        file=sys.stderr,
                    )
                    sys.exit(1)
                if linked_prof is not None and linked_prof.status in ("ARCHIVED", "ERASED"):
                    print(
                        f"[PRP Ownership Security Error] Cannot transfer ownership to membership with {linked_prof.status} profile.",
                        file=sys.stderr,
                    )
                    sys.exit(1)

            if args.admin_actor_subject and args.admin_actor_subject.strip():
                admin_sub = args.admin_actor_subject.strip()
                admin_mem = session.execute(
                    select(SpaceMembership)
                    .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
                    .where(
                        SpaceMembership.space_id == space.id,
                        SpaceMembership.status == "ACTIVE",
                        UserAccount.identity_provider == provider,
                        UserAccount.subject_id == admin_sub,
                        UserAccount.status == "ACTIVE",
                    )
                ).scalar_one_or_none()
                if admin_mem is None:
                    print(
                        f"[PRP Ownership Security Error] admin_actor_subject '{admin_sub}' is not an active member of space '{space.id}'.",
                        file=sys.stderr,
                    )
                    sys.exit(1)

            print("[PRP Ownership Dry Run] Validation successful:")
            print(f"  Space:          {space.name} ({space.id})")
            print(f"  Current Owner:  {current_owner.subject_id} ({current_owner.email}) -> Will become MEMBER")
            print(f"  New Owner:      {new_sub} -> Will become OWNER")
            print(f"  Reason:         {args.reason}")
            print("Rerun without --dry-run to commit.")
            return

    try:
        result = transfer_space_ownership(
            engine=engine,
            space_id=space_uuid,
            current_owner_subject=curr_sub,
            new_owner_subject=new_sub,
            new_owner_email=args.new_owner_email,
            admin_actor_subject=args.admin_actor_subject,
            reason=args.reason,
        )
        print("[PRP Ownership Success] Space ownership transferred successfully:")
        for k, v in result.items():
            print(f"  {k}: {v}")
    except Exception as exc:
        print(f"[PRP Ownership Fatal] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
