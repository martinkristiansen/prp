# 02 — Conceptual Domain Model (Revised)

- **Document status:** Discovery Deliverable (Revised Architecture Proposal — **Not Implemented**)
- **Baseline:** Post-Track A Platform Hardening (Alembic revision `010_space_modules`, `ADR-0003`)
- **Related:** [01_EXISTING_IDENTITY_DEPENDENCIES.md](./01_EXISTING_IDENTITY_DEPENDENCIES.md), [03_AUTHORIZATION_AND_DELEGATION.md](./03_AUTHORIZATION_AND_DELEGATION.md), [06_MIGRATION_STRATEGY.md](./06_MIGRATION_STRATEGY.md), [ADR-0004](../../adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md)

---

## 1. Validating the Three-Entity Hypothesis

**[Proposal]** Separating the overloaded `users` table (`app/models/identity.py:37-50`) into three explicit entities resolves every verified structural conflict in PRP without introducing new RBAC roles or weakening Space isolation:

| Entity | Proposed Table | Scope | Primary Responsibility | Login Required? |
|---|---|---|---|---|
| **`UserAccount`** | `user_accounts` | **Instance-level** *(deliberate, isolated exception to `SpaceScopedMixin`)* | Trusted IdP authentication identity (`identity_provider`, `subject_id`) & optional contact `email` | Yes (represents an authenticated external account) |
| **`SpaceMembership`** | `space_memberships` | **Space-scoped** (`SpaceScopedMixin`) | Access control & RBAC authorization (`role_id -> roles.id`), authenticated audit `actor_id` | Yes (links a `UserAccount` to a `Space`) |
| **`MemberProfile`** | `member_profiles` | **Space-scoped** (`SpaceScopedMixin`) | Space-local human participant (`display_name`, chores, rewards, future meal participation) | **No** (optional `0..1` link to `SpaceMembership`) |

---

## 2. Entity-Relationship Diagram (Proposed Target Model)

```mermaid
erDiagram
    USER_ACCOUNT ||--o{ SPACE_MEMBERSHIP : "authenticates_as"
    SPACE ||--|{ ROLE : "defines"
    SPACE ||--|{ SPACE_MEMBERSHIP : "grants_access"
    ROLE ||--o{ SPACE_MEMBERSHIP : "assigns_capabilities"
    SPACE ||--o{ MEMBER_PROFILE : "contains"
    SPACE_MEMBERSHIP |o--o| MEMBER_PROFILE : "linked_to"
    SPACE_MEMBERSHIP ||--o{ EVENT : "actor_id"
    MEMBER_PROFILE ||--o{ TASK_INSTANCE : "assigned_profile_id"
    MEMBER_PROFILE ||--o{ REWARD_LEDGER : "member_profile_id"

    USER_ACCOUNT {
        uuid id PK
        string identity_provider
        string subject_id
        string email
        string status
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    SPACE_MEMBERSHIP {
        uuid id PK
        uuid space_id FK
        uuid user_account_id FK
        uuid role_id FK
        string status
        timestamptz created_at
        timestamptz updated_at
        timestamptz revoked_at
    }

    MEMBER_PROFILE {
        uuid id PK
        uuid space_id FK
        uuid membership_id FK
        string display_name
        string profile_kind
        string household_role
        string status
        timestamptz expires_at
        timestamptz created_at
        timestamptz updated_at
        timestamptz archived_at
        timestamptz erased_at
    }
```

---

## 3. Detailed Entity Specifications & Revised Constraints (`D1`, `D2`)

### 3.1 `UserAccount` (`user_accounts`) — Revised `D1` (Trusted Identity Provider vs. Proxy Transport)

**[Proposal]**
- **Trusted Identity Provider vs. Proxy Transport Distinction:**
  - The reverse proxy (`Caddy` + `X-PRP-Proxy-Secret` in `app/core/auth.py:138-145`) is a **transport authentication boundary**, NOT the identity authority itself.
  - Each `UserAccount` MUST be namespaced by a configured **`identity_provider`** (e.g., `authentik-prod`, `oidc:https://auth.example.com`, or `dev-local` in development mode — NEVER an unvalidated client-supplied header!).
- **Resolved Uniqueness Consistency:**
  - The original discovery draft inconsistently referred to both globally unique `subject_id` and composite `(auth_provider, subject_id)`.
  - **Revised Standard:** Uniqueness is defined strictly on the **composite partial unique index**:
    `CREATE UNIQUE INDEX uq_user_accounts_provider_subject ON user_accounts (identity_provider, subject_id) WHERE subject_id IS NOT NULL;`
  - This guarantees uniqueness within each trusted IdP namespace while preventing subject-ID collisions if an instance ever migrates IdPs or runs dev vs. prod fixtures.
- **Proposed Columns & Constraints:**
  - `id`: `UUID(as_uuid=True)`, PK.
  - `identity_provider`: `String(100)`, `nullable=False` (configured server-side via `PRP_IDENTITY_PROVIDER`, default `'proxy-default'` in proxy mode, `'dev-local'` in development mode).
  - `subject_id`: `String(255)`, `nullable=True` (`CHECK ((status = 'ERASED' AND subject_id IS NULL) OR (status != 'ERASED' AND subject_id IS NOT NULL))`).
  - `email`: `String(255)`, `nullable=True` (**eliminates synthetic `@prp.local` hacks**; never used as silent auth or identity-merging key).
  - `status`: `String(20)`, `nullable=False`, `CHECK (status IN ('ACTIVE', 'SUSPENDED', 'ERASED'))`, default `'ACTIVE'`.
  - `created_at`, `updated_at`, `deleted_at`: `DateTime(timezone=True)`.
- **Proposed Account Lifecycle & Provisioning Rules (`OD-14`):**
  1. **First-login provisioning:** Fail-closed by default (`401 Unauthorized` for unrecognized `(identity_provider, subject_id)`). Accounts are created ONLY via: (a) `bootstrap_production_database` / `bootstrap_database`, (b) `OWNER`-initiated Space invitation/membership grant (`PPL-022`), or (c) optional explicit server-side `PRP_ALLOW_SELF_PROVISION=1` if approved in `OD-14`.
  2. **Accounts without memberships:** A valid `ACTIVE` `UserAccount` with `0` active `SpaceMembership` rows authenticates cleanly on `GET /api/spaces` returning `{"spaces": []}` (never leaks other Spaces; `POST /api/spaces` policy decided in `OD-14`).
  3. **Account suspension (`status = 'SUSPENDED'`):** Immediately rejected at authentication boundary (`403 Account suspended` or `401`) across all Spaces without mutating `SpaceMembership` or `MemberProfile`.
  4. **Account reactivation (`SUSPENDED -> ACTIVE`):** Explicit instance-admin action restoring authentication without losing Space memberships.
  5. **Production vs. Development identity sources:** Production strictly requires `PRP_AUTH_MODE=proxy` + `X-PRP-Proxy-Secret` + configured `identity_provider` (`Remote-Subject` / `X-Authentik-Uid`); development mode uses `identity_provider='dev-local'` strictly on localhost. Silent email or username-based identity merging is **strictly forbidden**.

### 3.2 `SpaceMembership` (`space_memberships`) — Revised `D2` Referential Integrity

**[Proposal]**
- **Supporting Unique Constraints Required for Composite Space-Scoped FKs:**
  - `roles`: Add `UNIQUE (space_id, id)` (`uq_roles_space_id_id`) alongside existing `uq_space_role_name (space_id, name)`.
  - `space_memberships`: Add `UNIQUE (space_id, id)` (`uq_space_memberships_space_id_id`).
- **Proposed Columns & Constraints:**
  - `id`: `UUID(as_uuid=True)`, PK (**preserves legacy `users.id` 1:1** during migration!).
  - `space_id`: `UUID`, FK `spaces.id`, `nullable=False`, indexed.
  - `user_account_id`: `UUID`, FK `user_accounts.id` **`ON DELETE SET NULL`**, `nullable=True`.
  - `role_id`: `UUID`, `nullable=False`.
    - **PostgreSQL composite FK:** `FOREIGN KEY (space_id, role_id) REFERENCES roles(space_id, id) ON DELETE RESTRICT` — makes cross-Space role assignment **impossible at the database layer** (closing at schema level the bug hardened in application code during Track A!).
  - `status`: `String(20)`, `nullable=False`, `CHECK (status IN ('ACTIVE', 'REVOKED'))`, default `'ACTIVE'`.
  - **ACTIVE-Requires-Account Invariant (`CHECK` constraint):**
    `CHECK ((status != 'ACTIVE') OR (user_account_id IS NOT NULL))` — guarantees an `ACTIVE` membership ALWAYS references a valid `UserAccount` (so `ON DELETE SET NULL` on `user_account_id` is only valid after `status` is set to `'REVOKED'`, enforcing ordered revocation before account deletion!).
  - **Partial Unique Index:**
    `CREATE UNIQUE INDEX uq_space_memberships_space_account ON space_memberships (space_id, user_account_id) WHERE user_account_id IS NOT NULL;`
  - `created_at`, `updated_at`, `revoked_at`: `DateTime(timezone=True)`.

### 3.3 `MemberProfile` (`member_profiles`) — Revised `D2` Composite FK & Nullable Semantics

**[Proposal]**
- **Proposed Columns & Constraints (Minimal Core):**
  - `id`: `UUID(as_uuid=True)`, PK.
  - `space_id`: `UUID`, FK `spaces.id`, `nullable=False`, indexed.
  - `membership_id`: `UUID`, `nullable=True`.
  - `display_name`: `String(100)`, `nullable=True` (`CHECK ((status = 'ERASED' AND display_name IS NULL) OR (status != 'ERASED' AND display_name IS NOT NULL))`).
  - `profile_kind`: `String(20)`, `nullable=False`, `CHECK (profile_kind IN ('RESIDENT', 'GUEST'))`, default `'RESIDENT'`.
  - `household_role`: `String(30)`, `nullable=True` (purely descriptive metadata; grants zero API capabilities).
  - `status`: `String(20)`, `nullable=False`, `CHECK (status IN ('ACTIVE', 'ARCHIVED', 'EXPIRED', 'ERASED'))`, default `'ACTIVE'`.
  - `expires_at`: `DateTime(timezone=True)`, `nullable=True`.
  - `created_at`, `updated_at`, `archived_at`, `erased_at`: `DateTime(timezone=True)`.
- **Critical PostgreSQL Composite FK & `ON DELETE` Nuance (Revised `D2`):**
  - Composite Space-scoped FK: `FOREIGN KEY (space_id, membership_id) REFERENCES space_memberships(space_id, id)`
  - **Nullable Behavior (`MATCH SIMPLE`):** In PostgreSQL (and SQLite), default `MATCH SIMPLE` allows `membership_id IS NULL` even when `space_id IS NOT NULL` — so passive and guest profiles (`membership_id IS NULL`) pass the composite FK cleanly, while any non-null `membership_id` MUST belong to the exact same `space_id`!
  - **`ON DELETE` Compatibility Warning:** A naive composite `ON DELETE SET NULL` would attempt to set **both** `space_id` AND `membership_id` to `NULL`, failing because `space_id` is `NOT NULL`!
  - **Proposed Solution:** Use **`ON DELETE RESTRICT`** on the composite FK `(space_id, membership_id)` because `space_memberships` rows are **never hard-deleted** (they transition to `REVOKED` for audit integrity), and unlinking sets `membership_id = NULL` explicitly in application code. *(Alternatively, PostgreSQL 15+ supports column-specific `ON DELETE SET NULL (membership_id)`, though SQLite does not support column-list `ON DELETE SET NULL`; `ON DELETE RESTRICT` is 100% consistent across both PostgreSQL 16 and SQLite!)*
- **Supporting Indexes & Uniqueness:**
  - `UNIQUE (space_id, id)` (`uq_member_profiles_space_id_id`) — target for composite FKs from `task_instances`, `reward_ledger`, etc.
  - `CREATE UNIQUE INDEX uq_member_profiles_space_membership ON member_profiles (space_id, membership_id) WHERE membership_id IS NOT NULL;`
  - `INDEX idx_member_profiles_space_status (space_id, status)`.
- **Linking / Unlinking / Revocation Invariants:**
  - Linking requires `profile.status == 'ACTIVE'`, `profile.membership_id IS NULL`, `membership.status == 'ACTIVE'`, `membership.space_id == profile.space_id`, and `membership` not already linked.
  - Revoking `SpaceMembership` executes in the same transaction as handling the linked `MemberProfile` (`OD-04`).
  - **Constraint Verification Plan:** Every composite FK, partial unique index, and `CHECK` constraint MUST be verified with explicit negative `IntegrityError` tests against **both** SQLite (`PRAGMA foreign_keys=ON`) and PostgreSQL 16 CI (`postgres-integration-tests`).

---

## 4. Competing Architectural Alternatives Evaluation

### 4.1 Linking `MemberProfile` to `SpaceMembership` vs. `UserAccount` vs. Join Table

| Criterion | **Option A: `MemberProfile.membership_id -> SpaceMembership.id` (RECOMMENDED)** | Option B: `MemberProfile.user_account_id -> UserAccount.id` | Option C: Separate Join Table |
|---|---|---|---|
| **Structural Space Isolation** | **Strongest.** Composite FK `(space_id, membership_id)` prevents cross-Space linking at the DB layer. | **Weak.** Profile in Space A can point to an account with no membership in Space A. | Moderate; extra indirection. |
| **Revocation & Account Delete** | **Clean.** `SpaceMembership.status = 'REVOKED'` terminates access immediately; `user_account_id` nulls cleanly on account delete while preserving `Event.actor_id`. | Ambiguous; revoking membership leaves `MemberProfile.user_account_id` dangling unless synced everywhere. | Extra cleanup across 3 tables. |
| **Multi-Space Display Names** | **Native** (`"Pappa"` in Family, `"Martin"` in Workshop). | Native, but duplicates `(space_id, user_account_id)` binding. | Over-engineered for `0..1`. |

### 4.2 Existing RBAC Semantics
- `OWNER`, `MEMBER`, and `VIEWER` (`app/core/authorization.py:16-20`) remain **unchanged**. No new RBAC roles are introduced.
