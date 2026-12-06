"""
User Identity Migration Utility for Personal Resource Planner (PRP)

Provides an explicit, reviewed, audited migration process to map legacy or
unmapped user records (with NULL or outdated subject_id) to provider-issued
stable subject identifiers.

Maintains backward compatibility without allowing silent runtime email fallbacks.

Usage:
    python scripts/migrate_user_identities.py --list-unmapped
    python scripts/migrate_user_identities.py --email user@domain.com --subject provider-sub-123 [--dry-run]
"""

import argparse
import os
import sys
import uuid
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.models import Space, SpaceMembership, UserAccount
from app.schemas.events import UserSubjectMigratedPayload
from app.services.event_service import emit_event
from app.services.identity_service import (
    audit_legacy_identities,
    get_configured_identity_provider,
    set_user_account_status,
)


def list_unmapped_users(session: Session):
    stmt = (
        select(SpaceMembership, Space.name)
        .join(Space, SpaceMembership.space_id == Space.id)
        .where(SpaceMembership.user_account_id.is_(None))
    )
    unmapped = session.execute(stmt).all()

    if not unmapped:
        print("[PRP Identity Migration] All space memberships currently have verified UserAccounts.")
        return

    print(f"[PRP Identity Migration] Found {len(unmapped)} membership(s) lacking a linked UserAccount:")
    print("-" * 80)
    print(f"{'Membership ID':<38} {'Space Name':<20} {'Status':<15}")
    print("-" * 80)
    for mem, space_name in unmapped:
        print(f"{str(mem.id):<38} {space_name[:18]:<20} {mem.status:<15}")
    print("-" * 80)


def migrate_user_subject(
    session: Session,
    email: str,
    target_subject: str,
    space_id: uuid.UUID | None = None,
    dry_run: bool = False,
) -> bool:
    cleaned_email = email.strip()
    cleaned_subject = target_subject.strip()
    provider = get_configured_identity_provider()

    stmt = (
        select(SpaceMembership)
        .outerjoin(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
        .where(UserAccount.email == cleaned_email)
    )
    if space_id is not None:
        stmt = stmt.where(SpaceMembership.space_id == space_id)

    memberships = session.execute(stmt).scalars().all()
    if not memberships:
        # Also support binding a REVOKED unmapped membership in the target space if specified
        if space_id is not None:
            memberships = session.execute(
                select(SpaceMembership).where(
                    SpaceMembership.space_id == space_id,
                    SpaceMembership.user_account_id.is_(None),
                )
            ).scalars().all()
        if not memberships:
            print(f"[Error] No membership or account found matching email '{email}'.", file=sys.stderr)
            return False

    if len(memberships) > 1 and space_id is None:
        print(
            f"[Error] Multiple memberships found for email '{email}' across multiple spaces. "
            "Please specify --space-id to target an exact space.",
            file=sys.stderr,
        )
        return False

    membership = memberships[0]
    existing_account = membership.user_account
    old_subject = existing_account.subject_id if existing_account is not None else None

    collision = session.execute(
        select(UserAccount).where(
            UserAccount.identity_provider == provider,
            UserAccount.subject_id == cleaned_subject,
        )
    ).scalar_one_or_none()
    if collision is not None and (existing_account is None or collision.id != existing_account.id):
        other_mem = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.space_id == membership.space_id,
                SpaceMembership.user_account_id == collision.id,
                SpaceMembership.id != membership.id,
            )
        ).scalar_one_or_none()
        if other_mem is not None:
            print(
                f"[Security Conflict] Subject identifier '{cleaned_subject}' is already assigned to membership {other_mem.id} in this space.",
                file=sys.stderr,
            )
            return False

    print("[Migration Review]")
    print(f"  Membership ID:   {membership.id}")
    print(f"  Space ID:        {membership.space_id}")
    print(f"  Email:           {cleaned_email}")
    print(f"  Current Subject: {old_subject or '<None>'}")
    print(f"  Target Subject:  {cleaned_subject}")
    print(f"  Dry Run:         {'Yes (No database modifications)' if dry_run else 'No (Committing changes)'}")

    if dry_run:
        print("[Migration Dry Run] Validation successful. Rerun without --dry-run to commit.")
        return True

    if existing_account is not None and existing_account.status != "ERASED":
        existing_account.subject_id = cleaned_subject
        existing_account.identity_provider = provider
        if not existing_account.email:
            existing_account.email = cleaned_email
    else:
        target_account = collision
        if target_account is None:
            target_account = UserAccount(
                id=uuid.uuid4(),
                identity_provider=provider,
                subject_id=cleaned_subject,
                email=cleaned_email,
                status="ACTIVE",
            )
            session.add(target_account)
            session.flush()
        membership.user_account_id = target_account.id
        membership.status = "ACTIVE"
        membership.revoked_at = None

    session.flush()

    migration_payload = UserSubjectMigratedPayload(
        user_id=str(membership.id),
        had_previous_subject=old_subject is not None,
        migration_type="explicit_reviewed_migration",
    ).model_dump()
    emit_event(
        session=session,
        space_id=membership.space_id,
        actor_id=membership.id,
        event_type="USER_SUBJECT_MIGRATED",
        payload=migration_payload,
    )
    session.commit()

    print(f"[Migration Success] Successfully bound membership {membership.id} to subject '{cleaned_subject}'.")
    return True


def run_preflight_audit(session: Session, strict: bool = False) -> bool:
    report = audit_legacy_identities(session)
    print("[PRP Pre-Flight Identity Audit]")
    print(f"  Total spaces:               {report['total_spaces']}")
    print(f"  Total legacy users:         {report['total_users']}")
    print(f"  NULL subject_id users:      {len(report['null_subject_users'])}")
    print(f"  Cross-space Role refs:      {len(report['cross_space_roles'])}")
    print(f"  Cross-space domain FK refs: {len(report['cross_space_domain_refs'])}")
    print(f"  Spaces missing valid OWNER: {len(report['spaces_missing_owner'])}")
    print(f"  Divergent multi-Space mail: {len(report['divergent_emails'])}")
    print(f"  Synthetic @prp.local mails: {len(report['synthetic_prp_local_emails'])}")
    if report["has_blocking_anomalies"]:
        print(
            f"[PRP Pre-Flight Audit] Found {report['blocking_count']} blocking anomaly/anomalies.",
            file=sys.stderr,
        )
        return not strict
    print("[PRP Pre-Flight Audit] PASS: Zero blocking anomalies detected.")
    return True


def _update_account_status_cli(session: Session, identifier: str, new_status: str) -> bool:
    ident = identifier.strip()
    account = None
    try:
        account_uuid = uuid.UUID(ident)
        account = session.execute(
            select(UserAccount).where(UserAccount.id == account_uuid)
        ).scalar_one_or_none()
    except ValueError:
        pass
    if account is None:
        account = session.execute(
            select(UserAccount).where(UserAccount.subject_id == ident)
        ).scalars().first()
    if account is None:
        print(f"[Error] No UserAccount found matching '{ident}'.", file=sys.stderr)
        return False

    try:
        updated = set_user_account_status(session, account.id, new_status)
        session.commit()
        print(f"[PRP Account Status] UserAccount {updated.id} status set to '{updated.status}'.")
        return True
    except ValueError as exc:
        session.rollback()
        print(f"[Error] {exc}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Explicit, audited user identity migration utility for PRP."
    )
    parser.add_argument("--list-unmapped", action="store_true", help="List all users currently lacking a subject_id.")
    parser.add_argument("--audit-preflight", action="store_true", help="Run read-only pre-flight identity and FK audit.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if --audit-preflight finds blocking anomalies.")
    parser.add_argument("--suspend-account", help="Suspend a UserAccount by UUID or subject_id.")
    parser.add_argument("--reactivate-account", help="Reactivate a suspended UserAccount by UUID or subject_id.")
    parser.add_argument("--email", help="Target user email address.")
    parser.add_argument("--subject", help="New verified provider-issued subject identifier.")
    parser.add_argument("--space-id", help="Optional Space UUID if user belongs to a specific space.")
    parser.add_argument("--dry-run", action="store_true", help="Preview migration without modifying data.")
    parser.add_argument("--db-url", default=os.getenv("DATABASE_URL"), help="Database connection URL (defaults to DATABASE_URL environment variable).")

    args = parser.parse_args()

    db_url = args.db_url
    if not db_url:
        print("Error: DATABASE_URL must be specified via --db-url argument or DATABASE_URL environment variable.", file=sys.stderr)
        sys.exit(1)

    engine = create_engine(db_url)
    with Session(engine) as session:
        if args.audit_preflight:
            ok = run_preflight_audit(session, strict=args.strict)
            if not ok:
                sys.exit(1)
            return

        if args.suspend_account:
            if not _update_account_status_cli(session, args.suspend_account, "SUSPENDED"):
                sys.exit(1)
            return

        if args.reactivate_account:
            if not _update_account_status_cli(session, args.reactivate_account, "ACTIVE"):
                sys.exit(1)
            return

        if args.list_unmapped:
            list_unmapped_users(session)
            return

        if not args.email or not args.subject:
            print("Error: Both --email and --subject are required to perform an identity migration.", file=sys.stderr)
            parser.print_help()
            sys.exit(1)

        space_uuid = None
        if args.space_id:
            try:
                space_uuid = uuid.UUID(args.space_id.strip())
            except ValueError:
                print(f"Error: Invalid space-id UUID format: '{args.space_id}'", file=sys.stderr)
                sys.exit(1)

        success = migrate_user_subject(
            session=session,
            email=args.email,
            target_subject=args.subject.strip(),
            space_id=space_uuid,
            dry_run=args.dry_run,
        )
        if not success:
            sys.exit(1)


if __name__ == "__main__":
    main()
