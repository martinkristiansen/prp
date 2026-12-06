"""idempotently backfill user_accounts, space_memberships, member_profiles and profile references (People Foundations Inc 1)

Revision ID: 012_backfill_identity_and_people
Revises: 011_identity_and_people_foundations
Create Date: 2026-12-06 10:26:00.000000

"""
from typing import Sequence, Union
import os
import uuid
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "012_backfill_identity_and_people"
down_revision: Union[str, None] = "011_identity_and_people_foundations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _derive_display_name(email: str | None, role_name: str | None) -> str:
    cleaned = (email or "").strip()
    if cleaned and not cleaned.lower().endswith("@prp.local"):
        local = cleaned.split("@", 1)[0].replace(".", " ").replace("_", " ").replace("-", " ").strip()
        if local:
            return local.title()[:100]
    if cleaned.lower().endswith("@prp.local"):
        local = cleaned.split("@", 1)[0].strip()
        if local and local.lower() not in ("dev", "owner", "admin"):
            return local.replace(".", " ").replace("_", " ").replace("-", " ").title()[:100]
    if (role_name or "").upper() == "OWNER":
        return "Owner"
    if (role_name or "").upper() == "VIEWER":
        return "Viewer"
    return "Member"


def _resolve_provider(subject_id: str) -> str:
    configured = (os.getenv("PRP_IDENTITY_PROVIDER") or "").strip()
    if configured:
        return configured
    if subject_id == "dev-owner":
        return "dev-local"
    return "proxy-default"


def _derive_reason_code(points_delta: int, instance_id, reason: str | None) -> str:
    if points_delta < 0:
        return "REWARD_REDEEMED"
    if instance_id is not None:
        return "TASK_COMPLETED"
    r = (reason or "").strip().lower()
    if "quest" in r:
        return "QUEST_CLAIMED"
    return "MANUAL_ADJUSTMENT"


def _to_uuid(val) -> uuid.UUID:
    return val if isinstance(val, uuid.UUID) else uuid.UUID(str(val))


def upgrade() -> None:
    bind = op.get_bind()

    roles_tbl = sa.table(
        "roles",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String(50)),
    )
    users_tbl = sa.table(
        "users",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("role_id", postgresql.UUID(as_uuid=True)),
        sa.column("subject_id", sa.String(255)),
        sa.column("email", sa.String(255)),
    )
    accounts_tbl = sa.table(
        "user_accounts",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("identity_provider", sa.String(100)),
        sa.column("subject_id", sa.String(255)),
        sa.column("email", sa.String(255)),
        sa.column("status", sa.String(20)),
    )
    memberships_tbl = sa.table(
        "space_memberships",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("user_account_id", postgresql.UUID(as_uuid=True)),
        sa.column("role_id", postgresql.UUID(as_uuid=True)),
        sa.column("status", sa.String(20)),
    )
    profiles_tbl = sa.table(
        "member_profiles",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("membership_id", postgresql.UUID(as_uuid=True)),
        sa.column("display_name", sa.String(100)),
        sa.column("profile_kind", sa.String(20)),
        sa.column("eligible_for_rotation", sa.Boolean()),
        sa.column("status", sa.String(20)),
    )
    task_defs_tbl = sa.table(
        "task_definitions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("default_assignee_id", postgresql.UUID(as_uuid=True)),
        sa.column("last_assigned_member_id", postgresql.UUID(as_uuid=True)),
        sa.column("default_assignee_profile_id", postgresql.UUID(as_uuid=True)),
        sa.column("last_assigned_profile_id", postgresql.UUID(as_uuid=True)),
    )
    task_insts_tbl = sa.table(
        "task_instances",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("assigned_to", postgresql.UUID(as_uuid=True)),
        sa.column("assigned_profile_id", postgresql.UUID(as_uuid=True)),
    )
    reward_tbl = sa.table(
        "reward_ledger",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("space_id", postgresql.UUID(as_uuid=True)),
        sa.column("member_id", postgresql.UUID(as_uuid=True)),
        sa.column("member_profile_id", postgresql.UUID(as_uuid=True)),
        sa.column("instance_id", postgresql.UUID(as_uuid=True)),
        sa.column("points_delta", sa.Integer()),
        sa.column("reason", sa.String(255)),
        sa.column("reason_code", sa.String(40)),
    )

    # Load existing roles map: (space_id, role_id) -> role_name
    role_name_by_key: dict[tuple[uuid.UUID, uuid.UUID], str] = {
        (_to_uuid(r[1]), _to_uuid(r[0])): str(r[2])
        for r in bind.execute(sa.select(roles_tbl.c.id, roles_tbl.c.space_id, roles_tbl.c.name)).all()
    }

    # Load existing accounts: (identity_provider, subject_id) -> account_id
    account_by_key: dict[tuple[str, str], uuid.UUID] = {
        (str(r[1]), str(r[2])): _to_uuid(r[0])
        for r in bind.execute(
            sa.select(accounts_tbl.c.id, accounts_tbl.c.identity_provider, accounts_tbl.c.subject_id).where(
                accounts_tbl.c.subject_id.is_not(None)
            )
        ).all()
    }

    # Load existing memberships and profiles
    existing_membership_ids: set[uuid.UUID] = {
        _to_uuid(r[0]) for r in bind.execute(sa.select(memberships_tbl.c.id)).all()
    }
    profile_by_membership: dict[tuple[uuid.UUID, uuid.UUID], uuid.UUID] = {
        (_to_uuid(r[1]), _to_uuid(r[2])): _to_uuid(r[0])
        for r in bind.execute(
            sa.select(profiles_tbl.c.id, profiles_tbl.c.space_id, profiles_tbl.c.membership_id).where(
                profiles_tbl.c.membership_id.is_not(None)
            )
        ).all()
    }

    legacy_users = bind.execute(
        sa.select(
            users_tbl.c.id,
            users_tbl.c.space_id,
            users_tbl.c.role_id,
            users_tbl.c.subject_id,
            users_tbl.c.email,
        )
    ).all()

    new_accounts: list[dict] = []
    new_memberships: list[dict] = []
    new_profiles: list[dict] = []

    for row in legacy_users:
        uid = _to_uuid(row[0])
        sid = _to_uuid(row[1])
        rid = _to_uuid(row[2])
        subj = (row[3] or "").strip() or None
        email = (row[4] or "").strip() or None
        role_name = role_name_by_key.get((sid, rid))

        # Skip orphaned cross-space role references rather than crashing mid-backfill
        if role_name is None:
            continue

        account_id: uuid.UUID | None = None
        if subj is not None:
            provider = _resolve_provider(subj)
            key = (provider, subj)
            account_id = account_by_key.get(key)
            if account_id is None:
                account_id = uuid.uuid4()
                account_by_key[key] = account_id
                clean_email = None if (email and email.lower().endswith("@prp.local")) else email
                new_accounts.append(
                    {
                        "id": account_id,
                        "identity_provider": provider,
                        "subject_id": subj,
                        "email": clean_email,
                        "status": "ACTIVE",
                    }
                )

        if uid not in existing_membership_ids:
            existing_membership_ids.add(uid)
            new_memberships.append(
                {
                    "id": uid,
                    "space_id": sid,
                    "user_account_id": account_id,
                    "role_id": rid,
                    "status": "ACTIVE" if account_id is not None else "REVOKED",
                }
            )

        if (sid, uid) not in profile_by_membership:
            pid = uuid.uuid4()
            profile_by_membership[(sid, uid)] = pid
            new_profiles.append(
                {
                    "id": pid,
                    "space_id": sid,
                    "membership_id": uid,
                    "display_name": _derive_display_name(email, role_name),
                    "profile_kind": "RESIDENT",
                    "eligible_for_rotation": role_name.upper() != "VIEWER",
                    "status": "ACTIVE",
                }
            )

    if new_accounts:
        op.bulk_insert(accounts_tbl, new_accounts)
    if new_memberships:
        op.bulk_insert(memberships_tbl, new_memberships)
    if new_profiles:
        op.bulk_insert(profiles_tbl, new_profiles)

    is_sqlite = bind.dialect.name == "sqlite"

    def _db_uuid(val: uuid.UUID) -> str:
        return val.hex if is_sqlite else str(val)

    def _row_id(val):
        return val if is_sqlite else str(val)

    # Backfill task_definitions profile references where NULL
    td_rows = bind.execute(
        sa.text(
            "SELECT id, space_id, default_assignee_id, last_assigned_member_id, "
            "default_assignee_profile_id, last_assigned_profile_id FROM task_definitions"
        )
    ).all()
    for td_id, sid, def_uid, last_uid, def_pid, last_pid in td_rows:
        sid_u = _to_uuid(sid)
        updates: dict = {}
        if def_uid is not None and def_pid is None:
            mapped = profile_by_membership.get((sid_u, _to_uuid(def_uid)))
            if mapped is not None:
                updates["default_assignee_profile_id"] = _db_uuid(mapped)
        if last_uid is not None and last_pid is None:
            mapped = profile_by_membership.get((sid_u, _to_uuid(last_uid)))
            if mapped is not None:
                updates["last_assigned_profile_id"] = _db_uuid(mapped)
        if updates:
            set_clause = ", ".join(f"{col} = :{col}" for col in updates)
            bind.execute(
                sa.text(f"UPDATE task_definitions SET {set_clause} WHERE id = :row_id"),
                {**updates, "row_id": _row_id(td_id)},
            )

    # Backfill task_instances.assigned_profile_id where NULL
    ti_rows = bind.execute(
        sa.text(
            "SELECT id, space_id, assigned_to FROM task_instances "
            "WHERE assigned_to IS NOT NULL AND assigned_profile_id IS NULL"
        )
    ).all()
    for ti_id, sid, assigned_uid in ti_rows:
        mapped = profile_by_membership.get((_to_uuid(sid), _to_uuid(assigned_uid)))
        if mapped is not None:
            bind.execute(
                sa.text("UPDATE task_instances SET assigned_profile_id = :pid WHERE id = :row_id"),
                {"pid": _db_uuid(mapped), "row_id": _row_id(ti_id)},
            )

    # Backfill reward_ledger.member_profile_id & reason_code where NULL (OD-10, OD-17)
    rl_rows = bind.execute(
        sa.text(
            "SELECT id, space_id, member_id, member_profile_id, instance_id, points_delta, reason, reason_code "
            "FROM reward_ledger"
        )
    ).all()
    for rl_id, sid, member_uid, mp_id, inst_id, pts_delta, reason, reason_code in rl_rows:
        updates = {}
        if mp_id is None and member_uid is not None:
            mapped = profile_by_membership.get((_to_uuid(sid), _to_uuid(member_uid)))
            if mapped is not None:
                updates["member_profile_id"] = _db_uuid(mapped)
        if reason_code is None:
            updates["reason_code"] = _derive_reason_code(int(pts_delta or 0), inst_id, reason)
        if updates:
            set_clause = ", ".join(f"{col} = :{col}" for col in updates)
            bind.execute(
                sa.text(f"UPDATE reward_ledger SET {set_clause} WHERE id = :row_id"),
                {**updates, "row_id": _row_id(rl_id)},
            )


def downgrade() -> None:
    # Data backfill downgrade is a safe no-op; revision 011 downgrade removes the new tables/columns.
    pass
