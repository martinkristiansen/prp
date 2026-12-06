from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from sqlalchemy import inspect as sa_inspect, select, text
from sqlalchemy.orm import Session

from app.models.events import Event
from app.models.identity import (
    MemberProfile,
    Role,
    Space,
    SpaceMembership,
    UserAccount,
)
from app.models.tasks import RewardLedger, TaskDefinition, TaskInstance


def get_configured_identity_provider(auth_mode: str | None = None) -> str:
    """
    Returns the server-configured trusted identity provider namespace (`D1`).
    NEVER derived from untrusted client headers.
    """
    configured = (os.getenv("PRP_IDENTITY_PROVIDER") or "").strip()
    if configured:
        return configured

    resolved_mode = (auth_mode or os.getenv("PRP_AUTH_MODE") or "").strip().lower()
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    is_production = app_env in ("production", "staging", "prod")
    if resolved_mode == "development" and not is_production:
        return "dev-local"
    return "proxy-default"


def derive_default_display_name(email: str | None, fallback: str = "Owner") -> str:
    """
    Derives a clean, human-friendly default display_name without exposing synthetic `@prp.local` suffixes.
    """
    cleaned = (email or "").strip()
    if cleaned and not cleaned.lower().endswith("@prp.local"):
        local = (
            cleaned.split("@", 1)[0]
            .replace(".", " ")
            .replace("_", " ")
            .replace("-", " ")
            .strip()
        )
        if local:
            return local.title()[:100]
    if cleaned.lower().endswith("@prp.local"):
        local = cleaned.split("@", 1)[0].strip()
        if local and local.lower() not in ("dev", "owner", "admin"):
            formatted = local.replace(".", " ").replace("_", " ").replace("-", " ").strip()
            if formatted:
                return formatted.title()[:100]
    return (fallback or "Member").strip()[:100] or "Member"


def create_membership_with_identity(
    session: Session,
    space_id: uuid.UUID,
    role_id: uuid.UUID,
    subject_id: str | None,
    email: str | None = None,
    identity_provider: str | None = None,
    display_name: str | None = None,
    membership_id: uuid.UUID | None = None,
    status: str | None = None,
) -> tuple[UserAccount | None, SpaceMembership, MemberProfile]:
    """
    Idempotently creates or updates `UserAccount`, `SpaceMembership`, and linked default `MemberProfile`
    (`OD-11`, `OD-18`) without relying on any legacy `users` table.
    """
    subject = (subject_id or "").strip() or None
    provider = (identity_provider or "").strip() or (
        "dev-local"
        if subject == "dev-owner" and not (os.getenv("PRP_IDENTITY_PROVIDER") or "").strip()
        else get_configured_identity_provider()
    )

    role = session.execute(
        select(Role).where(Role.id == role_id, Role.space_id == space_id)
    ).scalar_one_or_none()
    role_name = role.name if role else "MEMBER"

    account: UserAccount | None = None
    if subject is not None:
        account = session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == provider,
                UserAccount.subject_id == subject,
            )
        ).scalar_one_or_none()
        if account is None:
            clean_email = (
                None
                if not email or email.strip().lower().endswith("@prp.local")
                else email.strip()
            )
            account = UserAccount(
                id=uuid.uuid4(),
                identity_provider=provider,
                subject_id=subject,
                email=clean_email,
                status="ACTIVE",
            )
            session.add(account)
            session.flush()
        elif email and not account.email and not email.strip().lower().endswith("@prp.local"):
            account.email = email.strip()
            session.flush()

    membership: SpaceMembership | None = None
    if membership_id is not None:
        membership = session.execute(
            select(SpaceMembership).where(SpaceMembership.id == membership_id)
        ).scalar_one_or_none()
    if membership is None and account is not None:
        membership = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.space_id == space_id,
                SpaceMembership.user_account_id == account.id,
            )
        ).scalar_one_or_none()

    resolved_status = (status or ("ACTIVE" if account is not None else "REVOKED")).strip().upper()
    if membership is None:
        membership = SpaceMembership(
            id=membership_id or uuid.uuid4(),
            space_id=space_id,
            user_account_id=account.id if account is not None else None,
            role_id=role_id,
            status=resolved_status,
        )
        session.add(membership)
        session.flush()
    else:
        if membership.role_id != role_id:
            membership.role_id = role_id
        if account is not None and membership.user_account_id is None and membership.status == "ACTIVE":
            membership.user_account_id = account.id
        session.flush()

    profile = session.execute(
        select(MemberProfile).where(
            MemberProfile.space_id == space_id,
            MemberProfile.membership_id == membership.id,
        )
    ).scalar_one_or_none()

    if profile is None:
        if membership.original_profile_id is not None:
            # BUG-011: Preserve intentional unlink/erasure — do not recreate a duplicate MemberProfile
            orig = session.execute(
                select(MemberProfile).where(
                    MemberProfile.id == membership.original_profile_id,
                    MemberProfile.space_id == space_id,
                )
            ).scalar_one_or_none()
            return account, membership, orig
        fallback_label = "Owner" if role_name == "OWNER" else ("Viewer" if role_name == "VIEWER" else "Member")
        resolved_name = (display_name or "").strip()[:100] or derive_default_display_name(
            email or (account.email if account else None), fallback=fallback_label
        )
        profile = MemberProfile(
            id=uuid.uuid4(),
            space_id=space_id,
            membership_id=membership.id,
            display_name=resolved_name,
            profile_kind="RESIDENT",
            eligible_for_rotation=(role_name != "VIEWER"),
            status="ACTIVE",
        )
        session.add(profile)
        session.flush()

    if membership.original_profile_id is None:
        membership.original_profile_id = profile.id
        session.flush()

    return account, membership, profile


def get_linked_profile_id_for_membership(
    session: Session,
    space_id: uuid.UUID,
    membership_id: uuid.UUID | None,
) -> uuid.UUID | None:
    """Returns the linked `MemberProfile.id` for `(space_id, membership_id)` if present."""
    if membership_id is None:
        return None
    return session.execute(
        select(MemberProfile.id).where(
            MemberProfile.space_id == space_id,
            MemberProfile.membership_id == membership_id,
        )
    ).scalar_one_or_none()


def set_user_account_status(
    session: Session,
    user_account_id: uuid.UUID,
    new_status: str,
    enforce_last_owner: bool = False,
) -> UserAccount:
    """
    Transitions a `UserAccount` between `ACTIVE` and `SUSPENDED` (`PPL-025`, `OD-14`).
    Erased accounts cannot be reactivated.
    When `enforce_last_owner=True`, blocks suspending the sole active OWNER of any Space (`BUG-006`).
    Emergency operator suspension (`enforce_last_owner=False`, default) remains reversible while
    `count_effective_active_owners` excludes suspended accounts from last-OWNER counts.
    """
    from app.core.authorization import count_effective_active_owners

    normalized = (new_status or "").strip().upper()
    if normalized not in ("ACTIVE", "SUSPENDED"):
        raise ValueError("new_status must be 'ACTIVE' or 'SUSPENDED'")

    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"

    acct_stmt = select(UserAccount).where(UserAccount.id == user_account_id)
    if is_pg:
        acct_stmt = acct_stmt.with_for_update()
    account = session.execute(acct_stmt).scalar_one_or_none()
    if account is None:
        raise LookupError(f"UserAccount '{user_account_id}' not found")
    if account.status == "ERASED":
        raise ValueError("Cannot change status of an ERASED UserAccount")

    if enforce_last_owner and normalized == "SUSPENDED" and account.status == "ACTIVE":
        memberships = session.execute(
            select(SpaceMembership)
            .where(
                SpaceMembership.user_account_id == account.id,
                SpaceMembership.status == "ACTIVE",
            )
            .order_by(SpaceMembership.space_id.asc(), SpaceMembership.id.asc())
        ).scalars().all()

        space_ids = sorted({m.space_id for m in memberships})
        for sid in space_ids:
            s_stmt = select(Space).where(Space.id == sid)
            if is_pg:
                s_stmt = s_stmt.with_for_update()
            session.execute(s_stmt).scalar_one_or_none()

        for mem in memberships:
            role = session.execute(
                select(Role).where(Role.id == mem.role_id, Role.space_id == mem.space_id)
            ).scalar_one_or_none()
            if role is not None and role.name == "OWNER":
                if count_effective_active_owners(session, mem.space_id) <= 1:
                    raise RuntimeError(
                        "Cannot suspend UserAccount while it is the sole active OWNER of a Space. "
                        "Transfer ownership or promote another OWNER first."
                    )

    account.status = normalized
    account.updated_at = datetime.now(timezone.utc)
    session.flush()
    return account


def _audit_pre_011_legacy_users(session: Session, existing_tables: set[str]) -> dict:
    """
    Pre-011 raw-SQL audit mode (`RISK-003`): audits legacy `users` schema before
    `user_accounts`/`space_memberships`/`member_profiles` tables exist.
    """
    spaces_rows = session.execute(text("SELECT id, name FROM spaces")).mappings().all()
    roles_rows = session.execute(text("SELECT id, space_id, name FROM roles")).mappings().all()
    users_rows = session.execute(
        text("SELECT id, space_id, role_id, subject_id, email FROM users")
    ).mappings().all()

    role_by_id = {str(r["id"]): r for r in roles_rows}
    user_by_id = {str(u["id"]): u for u in users_rows}

    null_subject_users: list[dict] = []
    cross_space_roles: list[dict] = []
    synthetic_emails: list[dict] = []
    emails_by_subject: dict[str, set[str]] = {}

    for u in users_rows:
        uid = str(u["id"])
        u_space = str(u["space_id"])
        subj = (u["subject_id"] or "").strip()
        email = (u["email"] or "").strip()
        if not subj:
            null_subject_users.append({"user_id": uid, "space_id": u_space})
        elif email:
            emails_by_subject.setdefault(subj, set()).add(email.lower())
        if email.lower().endswith("@prp.local"):
            synthetic_emails.append({"user_id": uid})

        r = role_by_id.get(str(u["role_id"]))
        if r is None or str(r["space_id"]) != u_space:
            cross_space_roles.append(
                {
                    "user_id": uid,
                    "user_space_id": u_space,
                    "role_id": str(u["role_id"]),
                    "role_space_id": str(r["space_id"]) if r else None,
                }
            )

    divergent_emails = [
        {"subject_id": subj, "email_count": len(emails)}
        for subj, emails in emails_by_subject.items()
        if len(emails) > 1
    ]

    cross_space_domain_refs: list[dict] = []
    if "events" in existing_tables:
        for ev in session.execute(text("SELECT id, space_id, actor_id FROM events")).mappings().all():
            target = user_by_id.get(str(ev["actor_id"]))
            if target is None or str(target["space_id"]) != str(ev["space_id"]):
                cross_space_domain_refs.append(
                    {"table": "events", "id": str(ev["id"]), "field": "actor_id"}
                )
    if "reward_ledger" in existing_tables:
        rl_cols = {c["name"] for c in sa_inspect(session.get_bind()).get_columns("reward_ledger")}
        if "member_id" in rl_cols:
            for rl in session.execute(
                text("SELECT id, space_id, member_id FROM reward_ledger WHERE member_id IS NOT NULL")
            ).mappings().all():
                target = user_by_id.get(str(rl["member_id"]))
                if target is None or str(target["space_id"]) != str(rl["space_id"]):
                    cross_space_domain_refs.append(
                        {"table": "reward_ledger", "id": str(rl["id"]), "field": "member_id"}
                    )

    spaces_missing_owner: list[dict] = []
    for sp in spaces_rows:
        sp_id = str(sp["id"])
        owner_role_ids = {
            str(r["id"]) for r in roles_rows if str(r["space_id"]) == sp_id and r["name"] == "OWNER"
        }
        has_valid_owner = any(
            str(u["space_id"]) == sp_id
            and str(u["role_id"]) in owner_role_ids
            and bool((u["subject_id"] or "").strip())
            for u in users_rows
        )
        if not has_valid_owner:
            spaces_missing_owner.append({"space_id": sp_id, "space_name": sp["name"]})

    blocking_count = (
        len(null_subject_users)
        + len(cross_space_roles)
        + len(cross_space_domain_refs)
        + len(spaces_missing_owner)
    )
    return {
        "schema_mode": "pre_011_legacy",
        "total_spaces": len(spaces_rows),
        "total_users": len(users_rows),
        "blocking_count": blocking_count,
        "has_blocking_anomalies": blocking_count > 0,
        "null_subject_users": null_subject_users,
        "cross_space_roles": cross_space_roles,
        "cross_space_domain_refs": cross_space_domain_refs,
        "spaces_missing_owner": spaces_missing_owner,
        "divergent_emails": divergent_emails,
        "synthetic_prp_local_emails": synthetic_emails,
    }


def audit_legacy_identities(session: Session) -> dict:
    """
    Read-only identity & Space FK integrity audit (`PPL-010`, updated post-`PPL-061` & `RISK-003`).
    Supports both pre-`011` legacy `users` databases (raw SQL) and canonical post-`015` databases.
    """
    existing_tables = set(sa_inspect(session.get_bind()).get_table_names())
    if "users" in existing_tables and "user_accounts" not in existing_tables:
        return _audit_pre_011_legacy_users(session, existing_tables)

    spaces = session.execute(select(Space)).scalars().all()
    roles = session.execute(select(Role)).scalars().all()
    accounts = session.execute(select(UserAccount)).scalars().all()
    memberships = session.execute(select(SpaceMembership)).scalars().all()
    profiles = session.execute(select(MemberProfile)).scalars().all()

    role_by_id = {r.id: r for r in roles}
    account_by_id = {a.id: a for a in accounts}
    membership_by_id = {m.id: m for m in memberships}
    profile_by_id = {p.id: p for p in profiles}

    null_subject_users: list[dict] = []
    cross_space_roles: list[dict] = []
    synthetic_emails: list[dict] = []
    emails_by_subject: dict[str, set[str]] = {}

    for m in memberships:
        acct = account_by_id.get(m.user_account_id) if m.user_account_id is not None else None
        subj = (acct.subject_id or "").strip() if acct is not None else ""
        if not subj:
            null_subject_users.append({"membership_id": str(m.id), "space_id": str(m.space_id)})
        elif acct is not None and acct.email:
            emails_by_subject.setdefault(subj, set()).add(acct.email.strip().lower())

        r = role_by_id.get(m.role_id)
        if r is None or r.space_id != m.space_id:
            cross_space_roles.append(
                {
                    "membership_id": str(m.id),
                    "membership_space_id": str(m.space_id),
                    "role_id": str(m.role_id),
                    "role_space_id": str(r.space_id) if r else None,
                }
            )

    for acct in accounts:
        if (acct.email or "").strip().lower().endswith("@prp.local"):
            synthetic_emails.append({"user_account_id": str(acct.id)})

    divergent_emails = [
        {"subject_id": subj, "email_count": len(emails)}
        for subj, emails in emails_by_subject.items()
        if len(emails) > 1
    ]

    cross_space_domain_refs: list[dict] = []
    for td in session.execute(select(TaskDefinition)).scalars().all():
        for field_name, pid in (
            ("default_assignee_profile_id", td.default_assignee_profile_id),
            ("last_assigned_profile_id", td.last_assigned_profile_id),
        ):
            if pid is not None:
                target = profile_by_id.get(pid)
                if target is None or target.space_id != td.space_id:
                    cross_space_domain_refs.append(
                        {"table": "task_definitions", "id": str(td.id), "field": field_name}
                    )

    for ti in session.execute(select(TaskInstance)).scalars().all():
        if ti.assigned_profile_id is not None:
            target = profile_by_id.get(ti.assigned_profile_id)
            if target is None or target.space_id != ti.space_id:
                cross_space_domain_refs.append(
                    {"table": "task_instances", "id": str(ti.id), "field": "assigned_profile_id"}
                )

    for rl in session.execute(select(RewardLedger)).scalars().all():
        target = profile_by_id.get(rl.member_profile_id)
        if target is None or target.space_id != rl.space_id:
            cross_space_domain_refs.append(
                {"table": "reward_ledger", "id": str(rl.id), "field": "member_profile_id"}
            )

    for ev in session.execute(select(Event)).scalars().all():
        target = membership_by_id.get(ev.actor_id)
        if target is None or target.space_id != ev.space_id:
            cross_space_domain_refs.append(
                {"table": "events", "id": str(ev.id), "field": "actor_id"}
            )

    spaces_missing_owner: list[dict] = []
    for sp in spaces:
        owner_role_ids = {r.id for r in roles if r.space_id == sp.id and r.name == "OWNER"}
        has_valid_owner = False
        for m in memberships:
            if m.space_id == sp.id and m.status == "ACTIVE" and m.role_id in owner_role_ids:
                acct = account_by_id.get(m.user_account_id) if m.user_account_id else None
                if acct is not None and acct.status == "ACTIVE" and bool((acct.subject_id or "").strip()):
                    has_valid_owner = True
                    break
        if not has_valid_owner:
            spaces_missing_owner.append({"space_id": str(sp.id), "space_name": sp.name})

    blocking_count = (
        len(null_subject_users)
        + len(cross_space_roles)
        + len(cross_space_domain_refs)
        + len(spaces_missing_owner)
    )

    return {
        "schema_mode": "canonical",
        "total_spaces": len(spaces),
        "total_users": len(memberships),
        "blocking_count": blocking_count,
        "has_blocking_anomalies": blocking_count > 0,
        "null_subject_users": null_subject_users,
        "cross_space_roles": cross_space_roles,
        "cross_space_domain_refs": cross_space_domain_refs,
        "spaces_missing_owner": spaces_missing_owner,
        "divergent_emails": divergent_emails,
        "synthetic_prp_local_emails": synthetic_emails,
    }
