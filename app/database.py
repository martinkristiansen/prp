import os
import sys
import uuid
from flask import g
from sqlalchemy import create_engine, inspect, text, select
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.pool import StaticPool

# Ensure SQLite compatibility for PostgreSQL specific column types
@compiles(UUID, "sqlite")
def compile_uuid_sqlite(type_, compiler, **kw):
    return "TEXT"

@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(type_, compiler, **kw):
    return "TEXT"


def bootstrap_production_database(
    engine,
    admin_subject: str | None = None,
    admin_email: str | None = None,
    space_id: uuid.UUID | None = None,
    space_name: str = "Primary Workshop",
) -> dict:
    """
    Explicit, idempotent production database bootstrap for clean PostgreSQL deployments after Alembic migrations.
    - Installs event immutability triggers (if not already applied by migrations).
    - Idempotently provisions the initial Space and standard Roles (OWNER, MEMBER, VIEWER).
    - Securely binds initial OWNER role to a verified provider-issued subject identifier.
    - Never grants ownership based on an unverified email address alone.
    - Idempotent: Never mutates existing spaces, roles, users, or data on re-run.
    """
    from app.models import Base, Space, Role, SpaceMembership, UserAccount

    # Fail closed: Ownership must NEVER be granted based on email alone in production.
    resolved_subject = (admin_subject or os.getenv("INITIAL_ADMIN_SUBJECT") or "").strip()
    if not resolved_subject:
        raise RuntimeError(
            "FATAL SECURITY REFUSAL: Production database bootstrap requires a verified, provider-issued subject "
            "identifier (INITIAL_ADMIN_SUBJECT). Ownership must never be granted based on an unverified email address alone."
        )

    resolved_email = (admin_email or os.getenv("INITIAL_ADMIN_EMAIL") or "").strip()
    if not resolved_email:
        resolved_email = f"{resolved_subject}@prp.local"

    default_space_id = space_id or uuid.UUID(os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111"))

    # Ensure schema & event immutability triggers exist
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        with engine.connect() as conn:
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

    with Session(engine) as session:
        # 1. Idempotently ensure Space exists (row-locked on PostgreSQL to serialize concurrent bootstrap)
        space_stmt = select(Space).where(Space.id == default_space_id)
        if engine.dialect.name == "postgresql":
            space_stmt = space_stmt.with_for_update()
        space = session.execute(space_stmt).scalar_one_or_none()

        if not space:
            space = Space(id=default_space_id, name=space_name)
            session.add(space)
            session.flush()

        # 2. Idempotently ensure standard Roles exist
        existing_roles = session.execute(
            select(Role).where(Role.space_id == space.id)
        ).scalars().all()
        role_map = {r.name: r for r in existing_roles}

        for role_name in ("OWNER", "MEMBER", "VIEWER"):
            if role_name not in role_map:
                new_role = Role(id=uuid.uuid4(), space_id=space.id, name=role_name)
                session.add(new_role)
                session.flush()
                role_map[role_name] = new_role

        owner_role = role_map["OWNER"]

        # 3. Securely and idempotently verify Space OWNER (via SpaceMembership + UserAccount)
        existing_owners = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.space_id == space.id,
                SpaceMembership.role_id == owner_role.id,
                SpaceMembership.status == "ACTIVE",
            )
        ).scalars().all()

        matching_owner = next((m for m in existing_owners if m.subject_id == resolved_subject), None)

        if existing_owners and not matching_owner:
            existing_sub = existing_owners[0].subject_id or existing_owners[0].email or str(existing_owners[0].id)
            raise RuntimeError(
                f"FATAL SECURITY REFUSAL: Space '{space.id}' already has an OWNER with subject identifier '{existing_sub}'. "
                f"Repeat bootstrap cannot create a new OWNER or reassign ownership with a conflicting subject identifier ('{resolved_subject}'). "
                "Ownership changes require an explicit, audited administrative process."
            )

        from app.core.module_registry import seed_default_space_modules
        from app.services.identity_service import create_membership_with_identity, get_configured_identity_provider

        provider = get_configured_identity_provider()
        created_user = False
        if matching_owner:
            owner_membership = matching_owner
        else:
            existing_acct = session.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == provider,
                    UserAccount.subject_id == resolved_subject,
                )
            ).scalar_one_or_none()
            if existing_acct is not None and existing_acct.status != "ACTIVE":
                raise RuntimeError(
                    f"FATAL SECURITY REFUSAL: Cannot bootstrap OWNER with {existing_acct.status} UserAccount '{resolved_subject}'."
                )

            existing_mem = session.execute(
                select(SpaceMembership)
                .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
                .where(
                    SpaceMembership.space_id == space.id,
                    UserAccount.identity_provider == provider,
                    UserAccount.subject_id == resolved_subject,
                )
            ).scalar_one_or_none()

            if existing_mem is not None:
                if existing_mem.status == "REVOKED":
                    raise RuntimeError(
                        f"FATAL SECURITY REFUSAL: Cannot reactivate REVOKED membership for '{resolved_subject}' during bootstrap."
                    )
                existing_mem.role_id = owner_role.id
                owner_membership = existing_mem
                session.flush()
            else:
                _, owner_membership, _ = create_membership_with_identity(
                    session=session,
                    space_id=space.id,
                    role_id=owner_role.id,
                    subject_id=resolved_subject,
                    email=resolved_email,
                    identity_provider=provider,
                )
                created_user = True

            from app.schemas.events import SpaceOwnershipInitializedPayload
            from app.services.event_service import emit_event

            init_payload = SpaceOwnershipInitializedPayload(
                space_id=str(space.id),
                space_name=space.name,
                owner_user_id=str(owner_membership.id),
                initial_bootstrap=True,
            ).model_dump(exclude_none=True)
            emit_event(
                session=session,
                space_id=space.id,
                actor_id=owner_membership.id,
                event_type="SPACE_OWNERSHIP_INITIALIZED",
                payload=init_payload,
            )

        seed_default_space_modules(session, space.id)

        session.commit()

        return {
            "status": "bootstrapped",
            "space_id": str(space.id),
            "space_name": space.name,
            "owner_user_id": str(owner_membership.id),
            "owner_membership_id": str(owner_membership.id),
            "owner_subject_id": owner_membership.subject_id,
            "owner_email": owner_membership.email or resolved_email,
            "created_new_owner": created_user,
        }


def transfer_space_ownership(
    engine,
    space_id: uuid.UUID,
    current_owner_subject: str,
    new_owner_subject: str,
    new_owner_email: str | None = None,
    admin_actor_subject: str | None = None,
    reason: str = "Administrative ownership transfer",
) -> dict:
    """
    Explicit, audited administrative process for transferring Space ownership.
    Requirements:
    - Target space must exist.
    - Verified stable subject identifiers are mandatory.
    - Must verify the current owner's subject identifier to prevent accidental/unauthorized overwrite.
    - Atomically demotes the current owner to MEMBER and promotes/creates the new OWNER.
    - Emits an immutable audit event 'SPACE_OWNERSHIP_TRANSFERRED' into the events log.
    """
    from app.core.authorization import is_membership_expired, is_membership_guest
    from app.models import MemberProfile, Space, Role, SpaceMembership, UserAccount
    from app.schemas.events import SpaceOwnershipTransferredPayload
    from app.services.event_service import emit_event
    from app.services.identity_service import create_membership_with_identity, get_configured_identity_provider

    curr_sub = (current_owner_subject or "").strip()
    new_sub = (new_owner_subject or "").strip()
    if not curr_sub:
        raise RuntimeError("FATAL SECURITY REFUSAL: Current owner subject identifier is required.")
    if not new_sub:
        raise RuntimeError("FATAL SECURITY REFUSAL: New owner subject identifier is required.")
    if curr_sub == new_sub:
        raise RuntimeError("FATAL REFUSAL: New owner subject must be different from current owner subject.")

    provider = get_configured_identity_provider()

    with Session(engine) as session:
        space_stmt = select(Space).where(Space.id == space_id)
        if engine.dialect.name == "postgresql":
            space_stmt = space_stmt.with_for_update()
        space = session.execute(space_stmt).scalar_one_or_none()
        if not space:
            raise RuntimeError(f"Space '{space_id}' not found.")

        roles = session.execute(
            select(Role).where(Role.space_id == space.id)
        ).scalars().all()
        role_map = {r.name: r for r in roles}
        if "OWNER" not in role_map or "MEMBER" not in role_map:
            raise RuntimeError(f"Standard roles (OWNER, MEMBER) not configured for space '{space.id}'.")

        owner_role = role_map["OWNER"]
        member_role = role_map["MEMBER"]

        # Verify current owner (scoped to configured identity_provider — BUG-016)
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

        current_owner = next((m for m in existing_owners if m.subject_id == curr_sub), None)
        if not current_owner:
            owner_subs = [m.subject_id for m in existing_owners if m.subject_id]
            raise RuntimeError(
                f"FATAL SECURITY REFUSAL: Provided current owner subject '{curr_sub}' does not match "
                f"the active owner of space '{space.id}' (active owner(s): {owner_subs})."
            )

        # Enforce equivalent domain invariants on target identity (BUG-016)
        target_account = session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == provider,
                UserAccount.subject_id == new_sub,
            )
        ).scalar_one_or_none()
        if target_account is not None and target_account.status != "ACTIVE":
            raise RuntimeError(
                f"FATAL SECURITY REFUSAL: Cannot transfer ownership to {target_account.status} UserAccount '{new_sub}'."
            )

        # Find or create new owner membership under configured identity_provider
        new_owner = session.execute(
            select(SpaceMembership)
            .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
            .where(
                SpaceMembership.space_id == space.id,
                UserAccount.identity_provider == provider,
                UserAccount.subject_id == new_sub,
            )
        ).scalar_one_or_none()

        if new_owner is not None:
            if new_owner.status != "ACTIVE":
                raise RuntimeError(
                    f"FATAL SECURITY REFUSAL: Cannot transfer ownership to {new_owner.status} SpaceMembership for '{new_sub}'."
                )
            linked_prof = session.execute(
                select(MemberProfile).where(
                    MemberProfile.space_id == space.id,
                    MemberProfile.membership_id == new_owner.id,
                )
            ).scalar_one_or_none()
            if is_membership_guest(new_owner, linked_prof) or is_membership_expired(new_owner, linked_prof):
                raise RuntimeError(
                    f"FATAL SECURITY REFUSAL: Cannot transfer ownership to temporary or expired GUEST '{new_sub}'."
                )
            if linked_prof is not None and linked_prof.status in ("ARCHIVED", "ERASED"):
                raise RuntimeError(
                    f"FATAL SECURITY REFUSAL: Cannot transfer ownership to membership with {linked_prof.status} profile."
                )
            new_owner.role_id = owner_role.id
        else:
            _, new_owner, _ = create_membership_with_identity(
                session=session,
                space_id=space.id,
                role_id=owner_role.id,
                subject_id=new_sub,
                email=new_owner_email,
                identity_provider=provider,
            )

        # Resolve optional admin_actor_subject if it corresponds to an active member of this Space (BUG-016)
        audit_actor_id = new_owner.id
        if admin_actor_subject and admin_actor_subject.strip():
            admin_sub = admin_actor_subject.strip()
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
            if admin_mem is not None:
                audit_actor_id = admin_mem.id

        # Demote current owner to MEMBER
        current_owner.role_id = member_role.id
        session.flush()

        # Emit immutable audit event via approved emit_event() with strict allowlist payload
        transfer_payload = SpaceOwnershipTransferredPayload(
            space_id=str(space.id),
            previous_owner_id=str(current_owner.id),
            new_owner_id=str(new_owner.id),
            has_reason=bool(reason and reason.strip()),
        ).model_dump()
        audit_event = emit_event(
            session=session,
            space_id=space.id,
            actor_id=audit_actor_id,
            event_type="SPACE_OWNERSHIP_TRANSFERRED",
            payload=transfer_payload,
        )
        session.commit()

        return {
            "status": "transferred",
            "space_id": str(space.id),
            "previous_owner_subject": current_owner.subject_id,
            "new_owner_subject": new_owner.subject_id,
            "audit_event_id": str(audit_event.id),
        }


def _ensure_dev_sqlite_columns(engine) -> None:
    """
    Idempotently adds new development columns to pre-existing local SQLite tables
    without destructive table drops. Only ever runs when is_production=False and dialect == sqlite.
    """
    if engine.dialect.name != "sqlite":
        return

    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    alter_statements: list[str] = []

    if "items" in existing_tables:
        item_cols = {c["name"] for c in insp.get_columns("items")}
        if "domain" not in item_cols:
            alter_statements.append(
                "ALTER TABLE items ADD COLUMN domain VARCHAR(20) NOT NULL DEFAULT 'ASSET'"
            )
        if "template_id" not in item_cols:
            alter_statements.append("ALTER TABLE items ADD COLUMN template_id TEXT NULL")
        if "precision_level" not in item_cols:
            alter_statements.append(
                "ALTER TABLE items ADD COLUMN precision_level VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED'"
            )

    if "procurement_items" in existing_tables:
        proc_cols = {c["name"] for c in insp.get_columns("procurement_items")}
        if "domain" not in proc_cols:
            alter_statements.append("ALTER TABLE procurement_items ADD COLUMN domain VARCHAR(20) NULL")
        if "template_id" not in proc_cols:
            alter_statements.append("ALTER TABLE procurement_items ADD COLUMN template_id TEXT NULL")

    if "task_resource_requirements" in existing_tables:
        trr_cols = {c["name"] for c in insp.get_columns("task_resource_requirements")}
        if "template_id" not in trr_cols:
            alter_statements.append(
                "ALTER TABLE task_resource_requirements ADD COLUMN template_id TEXT NULL"
            )
        if "ingredient_key" not in trr_cols:
            alter_statements.append(
                "ALTER TABLE task_resource_requirements ADD COLUMN ingredient_key VARCHAR(100) NULL"
            )
        if "unit" not in trr_cols:
            alter_statements.append(
                "ALTER TABLE task_resource_requirements ADD COLUMN unit VARCHAR(20) NULL"
            )

    if "task_definitions" in existing_tables:
        td_cols = {c["name"] for c in insp.get_columns("task_definitions")}
        if "default_assignee_profile_id" not in td_cols:
            alter_statements.append(
                "ALTER TABLE task_definitions ADD COLUMN default_assignee_profile_id TEXT NULL"
            )
        if "last_assigned_profile_id" not in td_cols:
            alter_statements.append(
                "ALTER TABLE task_definitions ADD COLUMN last_assigned_profile_id TEXT NULL"
            )

    if "task_instances" in existing_tables:
        ti_cols = {c["name"] for c in insp.get_columns("task_instances")}
        if "assigned_profile_id" not in ti_cols:
            alter_statements.append(
                "ALTER TABLE task_instances ADD COLUMN assigned_profile_id TEXT NULL"
            )

    if "reward_ledger" in existing_tables:
        rl_cols = {c["name"] for c in insp.get_columns("reward_ledger")}
        if "member_profile_id" not in rl_cols:
            alter_statements.append(
                "ALTER TABLE reward_ledger ADD COLUMN member_profile_id TEXT NULL"
            )
        if "reason_code" not in rl_cols:
            alter_statements.append(
                "ALTER TABLE reward_ledger ADD COLUMN reason_code VARCHAR(40) NULL"
            )

    if "space_memberships" in existing_tables:
        sm_cols = {c["name"] for c in insp.get_columns("space_memberships")}
        if "original_profile_id" not in sm_cols:
            alter_statements.append(
                "ALTER TABLE space_memberships ADD COLUMN original_profile_id TEXT NULL"
            )
        if "access_expires_at" not in sm_cols:
            alter_statements.append(
                "ALTER TABLE space_memberships ADD COLUMN access_expires_at DATETIME NULL"
            )

    if alter_statements:
        with engine.connect() as conn:
            for stmt in alter_statements:
                conn.execute(text(stmt))
            conn.commit()

    # Rebuild task_resource_requirements on SQLite if legacy table still has NOT NULL on resource_id
    insp = inspect(engine)
    if engine.dialect.name == "sqlite" and "task_resource_requirements" in set(insp.get_table_names()):
        trr_col_map = {c["name"]: c for c in insp.get_columns("task_resource_requirements")}
        if trr_col_map.get("resource_id") and trr_col_map["resource_id"].get("nullable") is False:
            with engine.connect() as conn:
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                conn.execute(text("DROP TABLE IF EXISTS task_resource_requirements__new"))
                conn.execute(text("""
                    CREATE TABLE task_resource_requirements__new (
                        id TEXT NOT NULL PRIMARY KEY,
                        space_id TEXT NOT NULL REFERENCES spaces(id),
                        task_def_id TEXT NOT NULL REFERENCES task_definitions(id) ON DELETE CASCADE,
                        resource_id TEXT NULL REFERENCES items(id) ON DELETE CASCADE,
                        template_id TEXT NULL REFERENCES item_templates(id) ON DELETE CASCADE,
                        ingredient_key VARCHAR(100) NULL,
                        unit VARCHAR(20) NULL,
                        quantity_needed NUMERIC(10, 2) NOT NULL DEFAULT 1.00,
                        is_consumable BOOLEAN NOT NULL DEFAULT 1,
                        CONSTRAINT ck_task_res_req_qty_non_negative CHECK (quantity_needed >= 0),
                        CONSTRAINT ck_task_res_req_target_present CHECK (
                            resource_id IS NOT NULL OR template_id IS NOT NULL OR ingredient_key IS NOT NULL
                        )
                    )
                """))
                conn.execute(text("""
                    INSERT INTO task_resource_requirements__new
                    (id, space_id, task_def_id, resource_id, template_id, ingredient_key, unit, quantity_needed, is_consumable)
                    SELECT id, space_id, task_def_id, resource_id, template_id, ingredient_key, unit, quantity_needed, is_consumable
                    FROM task_resource_requirements
                """))
                conn.execute(text("DROP TABLE task_resource_requirements"))
                conn.execute(text("ALTER TABLE task_resource_requirements__new RENAME TO task_resource_requirements"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_task_resource_requirements_space_id ON task_resource_requirements (space_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_task_resource_requirements_task_def_id ON task_resource_requirements (task_def_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_task_resource_requirements_resource_id ON task_resource_requirements (resource_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_task_resource_requirements_template_id ON task_resource_requirements (template_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS idx_task_resource_req_space ON task_resource_requirements (space_id, task_def_id)"))
                conn.execute(text("PRAGMA foreign_keys=ON"))
                conn.commit()


def bootstrap_database(
    engine,
    is_production: bool = False,
    admin_subject: str | None = None,
    admin_email: str | None = None,
    space_id: uuid.UUID | None = None,
    space_name: str | None = None,
):
    """
    Safe and idempotent database bootstrap for SQLite and PostgreSQL.
    - If is_production=True: executes bootstrap_production_database enforcing verified subject identity.
    - If is_production=False: seeds local dev environment (roles, dev user, demo hierarchy).
    """
    if is_production:
        return bootstrap_production_database(
            engine,
            admin_subject=admin_subject,
            admin_email=admin_email,
            space_id=space_id,
            space_name=space_name or "Primary Workshop",
        )

    from app.models import Base, Space, Role, SpaceMembership, Container, Item
    Base.metadata.create_all(engine)
    _ensure_dev_sqlite_columns(engine)

    # 1. Attach event immutability triggers
    if engine.dialect.name == "postgresql":
        with engine.connect() as conn:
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
    elif engine.dialect.name == "sqlite":
        with engine.connect() as conn:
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

    # 2. Seed default space and roles idempotently
    with Session(engine) as session:
        default_space_id = space_id or uuid.UUID(os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111"))
        space = session.execute(
            select(Space).where(Space.id == default_space_id)
        ).scalar_one_or_none()

        if not space:
            space = Space(id=default_space_id, name=space_name or "Primary Workshop")
            session.add(space)
            session.flush()

        # Ensure standard roles exist for this Space
        existing_roles = session.execute(
            select(Role).where(Role.space_id == space.id)
        ).scalars().all()
        role_map = {r.name: r for r in existing_roles}

        for role_name in ("OWNER", "MEMBER", "VIEWER"):
            if role_name not in role_map:
                new_role = Role(id=uuid.uuid4(), space_id=space.id, name=role_name)
                session.add(new_role)
                session.flush()
                role_map[role_name] = new_role

        owner_role = role_map["OWNER"]

        # Ensure initial dev owner membership exists without modifying existing memberships
        existing_memberships = session.execute(
            select(SpaceMembership).where(SpaceMembership.space_id == space.id)
        ).scalars().all()

        if not existing_memberships:
            from app.services.identity_service import create_membership_with_identity

            dev_user_id = uuid.UUID(os.getenv("DEV_USER_ID", "00000000-0000-0000-0000-000000000001"))
            dev_email = os.getenv("DEV_USER_EMAIL", "dev@prp.local")
            create_membership_with_identity(
                session=session,
                space_id=space.id,
                role_id=owner_role.id,
                subject_id="dev-owner",
                email=dev_email,
                identity_provider="dev-local",
                display_name="Owner",
                membership_id=dev_user_id,
            )

        # Seed dev containers and items only in development if container table is empty
        if not is_production:
            existing_containers = session.execute(
                select(Container).where(Container.space_id == space.id)
            ).scalars().all()

            if not existing_containers:
                loc = Container(
                    id=uuid.UUID("22222222-2222-2222-2222-222222222221"),
                    space_id=space.id,
                    name="Main Workshop",
                    code="LOC-MAIN",
                    container_type="LOCATION",
                    description="Primary development & hardware workspace",
                )
                furniture = Container(
                    id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
                    space_id=space.id,
                    parent_id=loc.id,
                    name="Workbench Alpha",
                    code="DESK-01",
                    container_type="FURNITURE",
                    description="Main electronics soldering bench",
                )
                box = Container(
                    id=uuid.UUID("22222222-2222-2222-2222-222222222223"),
                    space_id=space.id,
                    parent_id=furniture.id,
                    name="Electronics & Sensors Bin",
                    code="BIN-ELEC",
                    container_type="CONTAINER",
                    description="Microcontrollers, breakout boards, sensors",
                )
                bag = Container(
                    id=uuid.UUID("22222222-2222-2222-2222-222222222224"),
                    space_id=space.id,
                    parent_id=loc.id,
                    name="Field Diagnostics Kit",
                    code="BAG-FIELD",
                    container_type="BAG",
                    description="Portable debugging gear",
                )
                session.add_all([loc, furniture, box, bag])
                session.flush()

                item1 = Item(
                    id=uuid.uuid4(),
                    space_id=space.id,
                    container_id=box.id,
                    name="Raspberry Pi 4 (8GB)",
                    quantity=2,
                    unit="pcs",
                    status="AVAILABLE",
                    tags=["compute", "linux", "iot"],
                    item_metadata={"ram": "8GB", "firmware": "latest"},
                )
                item2 = Item(
                    id=uuid.uuid4(),
                    space_id=space.id,
                    container_id=box.id,
                    name="BME280 Temp/Humidity Sensor",
                    quantity=5,
                    unit="pcs",
                    status="AVAILABLE",
                    tags=["sensor", "i2c"],
                    item_metadata={"protocol": "I2C"},
                )
                item3 = Item(
                    id=uuid.uuid4(),
                    space_id=space.id,
                    container_id=bag.id,
                    name="Fluke Digital Multimeter",
                    quantity=1,
                    unit="pcs",
                    status="IN_USE",
                    tags=["tools", "meter"],
                    item_metadata={"model": "117", "calibrated": "2026-01-15"},
                )
                session.add_all([item1, item2, item3])

            from app.models import TaskDefinition
            existing_tasks = session.execute(
                select(TaskDefinition.id).where(TaskDefinition.space_id == space.id)
            ).scalars().first()
            if not existing_tasks:
                from app.services.task_seed_service import seed_household_tasks
                seed_household_tasks(
                    session=session,
                    space_id=space.id,
                    actor_id=None,
                    spawn_initial_instances=True,
                )

        from app.core.module_registry import seed_default_space_modules
        seed_default_space_modules(session, space.id)

        session.commit()


def init_engine():
    """
    Initializes database engine with explicit selection and fail-fast guarantees.
    - If TESTING=true: uses safe disposable in-memory SQLite without touching dev files.
    - In production-like environments: fails fast if DATABASE_URL is missing or unreachable.
    - In development: honors explicit DATABASE_URL (failing fast if configured PG is unreachable).
      Only falls back to local SQLite if DATABASE_URL is explicitly empty and PRP_ALLOW_SQLITE_FALLBACK is true.
    """
    # Test runner isolation guard
    if os.getenv("TESTING") == "true":
        return create_engine(
            "sqlite://",
            echo=False,
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )

    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    is_production_like = app_env in ("production", "staging", "prod")
    configured_url = os.getenv("DATABASE_URL")

    # Production-like environments MUST explicitly define DATABASE_URL and fail fast
    if is_production_like:
        if not configured_url:
            raise RuntimeError(
                f"FATAL: DATABASE_URL must be explicitly configured in '{app_env}' environment. "
                "Automatic SQLite fallback is strictly forbidden in production-like environments."
            )
        from sqlalchemy.engine import make_url
        parsed_db_url = make_url(configured_url)
        backend = parsed_db_url.get_backend_name()
        if backend not in ("postgresql", "postgres"):
            raise RuntimeError(
                f"FATAL SECURITY REFUSAL: Production environment '{app_env}' strictly requires a PostgreSQL database. "
                f"Configured backend '{backend}' is forbidden."
            )
        try:
            pg_engine = create_engine(configured_url, echo=False)
            with pg_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return pg_engine
        except Exception as exc:
            raise RuntimeError(
                f"FATAL: Database connection failed for configured DATABASE_URL in '{app_env}': {exc}"
            ) from exc

    # Development environment
    if configured_url:
        if configured_url.startswith("sqlite"):
            return create_engine(configured_url, echo=False)
        else:
            try:
                pg_engine = create_engine(configured_url, echo=False)
                with pg_engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                return pg_engine
            except Exception as exc:
                raise RuntimeError(
                    f"FATAL: Explicitly configured DATABASE_URL '{configured_url}' is unreachable: {exc}. "
                    "Fail-fast active; refusing to silently fallback to SQLite."
                ) from exc

    # Development fallback with explicit opt-in / warning
    allow_fallback = os.getenv("PRP_ALLOW_SQLITE_FALLBACK", "1").lower() in ("1", "true", "yes")
    if not allow_fallback:
        raise RuntimeError(
            "FATAL: DATABASE_URL is not set and automatic SQLite fallback is disabled (PRP_ALLOW_SQLITE_FALLBACK=0)."
        )

    sqlite_url = "sqlite:///prp_dev.db"
    return create_engine(sqlite_url, echo=False)


_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = init_engine()
    return _engine


def get_session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


def __getattr__(name: str):
    if name == "engine":
        return get_engine()
    if name == "SessionLocal":
        return get_session_factory()
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


def get_db_session() -> Session:
    """
    Retrieves or creates a scoped SQLAlchemy session for the current Flask request context.
    Falls back to a new SessionLocal if called outside a request context.
    """
    factory = getattr(sys.modules[__name__], "SessionLocal", None) or get_session_factory()
    try:
        if "db_session" not in g:
            g.db_session = factory()
        return g.db_session
    except RuntimeError:
        return factory()


def close_db_session(exception: BaseException | None = None) -> None:
    """
    Flask teardown_appcontext callback to close request database sessions.
    """
    session = g.pop("db_session", None)
    if session is not None:
        session.close()
