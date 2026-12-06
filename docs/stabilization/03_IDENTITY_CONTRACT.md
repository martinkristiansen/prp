# PRP Platform Integrity Release — Authoritative Identity Contract & Legacy Dependency Map

**Epic:** `STAB-01`  
**Status:** WP-00 Verified (Post-`f9860ef` / `PPL-061`)  
**Related Findings:** `BUG-004`, `BUG-005`, `BUG-010`, `BUG-011`, `BUG-014`, `BUG-015`, `RISK-004`, `TECH-001`  
**Related Governance:** `ADR-0004` (`D1`–`D6`), `OD-01`–`OD-22`

---

## 1. Authoritative Identity Contracts (Post-`f9860ef`)

Commit `f9860ef` (`015_drop_legacy_users.py`) dropped the legacy `users` table, removed the `User` ORM model, and dropped `task_definitions.default_assignee_id`, `task_definitions.last_assigned_member_id`, `task_instances.assigned_to`, and `reward_ledger.member_id`. The authoritative identity triad is:

| Entity | Scope | Primary Purpose | Authoritative Identifiers & Invariants |
|---|---|---|---|
| **`UserAccount`** (`user_accounts`) | Instance-level | Authentication & global account lifecycle (`ACTIVE` / `SUSPENDED` / `ERASED`) | `(identity_provider, subject_id)` unique when `subject_id IS NOT NULL`; server-configured `PRP_IDENTITY_PROVIDER`; zero silent email merging (`D1`, `OD-14`). |
| **`SpaceMembership`** (`space_memberships`) | Space-scoped | Space RBAC, audit actor (`events.actor_id`), creator FKs, and Space access expiration (`DEC-001`) | `UNIQUE (space_id, id)`; `UNIQUE (space_id, user_account_id)`; `original_profile_id` enforces `OD-18` one-human-per-membership lifetime invariant. |
| **`MemberProfile`** (`member_profiles`) | Space-scoped | Household participation (tasks, rotation, rewards) independent of login | `UNIQUE (space_id, id)`; optional `membership_id` (`0..1` linked vs. passive); **sole canonical owner of `RewardLedger.member_profile_id` (`NOT NULL`)**. |

---

## 2. Historical Attribution & Provenance Invariants (`OD-18`, `BUG-004`, `RISK-004`)

1. **Dual Attribution (`ADR-0004` D4):**
   - `Event.actor_id` = caller's `SpaceMembership.id` (who executed the HTTP/CLI action).
   - `TaskDefinition.default_assignee_profile_id`, `TaskInstance.assigned_profile_id`, `RewardLedger.member_profile_id` = participant's `MemberProfile.id` (whose household work/points are affected).
2. **Bidirectional One-Human-Per-Membership Invariant (`OD-18` + `DEC-004`):**
   - **Forward (`SpaceMembership -> MemberProfile`):** Once `SpaceMembership.original_profile_id` is set, that membership may never link to a different `MemberProfile`.
   - **Reverse (`MemberProfile -> SpaceMembership` — currently MISSING, `BUG-004`):** Once a `MemberProfile` has been linked to `SpaceMembership A` (recorded via `original_profile_id` or `original_membership_id`), it MUST NOT be silently linked to a different `SpaceMembership B` (preventing Account B from inheriting Human A's tasks, rewards, and PII export).
   - **No Silent Profile Recreation (`BUG-011`):** `create_membership_with_identity` and `grant_space_membership` reactivation must distinguish missing initial data from intentionally unlinked or erased profiles; they must never mint a second `MemberProfile` for a membership whose `original_profile_id` is already set.
3. **Canonical Reward Balance Identity (`BUG-015`):**
   - `RewardLedger.member_profile_id` (`NOT NULL`, composite FK `(space_id, member_profile_id) -> member_profiles(space_id, id)`) is the **single authoritative balance owner**.
   - All balance queries and redemptions MUST normalize any legacy `member_id` input through `validate_active_profile()` **before** domain checks and **re-validate** after acquiring `MemberProfile` `FOR UPDATE`.
4. **Historical Display Resolution (`RISK-004`):**
   - `ERASED` profiles ALWAYS resolve to `display_name = None` (UI renders localized `"Former member"` / `"Tidligere medlem"`), NEVER falling back to `email` or `subject_id`.
   - Unlinked `ACTIVE` passive profiles (`membership_id IS NULL` via `/unlink` or `KEEP_PASSIVE` revocation) SHOULD still resolve historical `actor_display_names[membership_id]` via `SpaceMembership.original_profile_id` when that profile is non-`ERASED` (`app/services/people_service.py:160-162`).
   - Frontend must distinguish loading/API-error states from erased actors so active users are never mislabeled `"Former member"`.

---

## 3. Complete Legacy Dependency Map (`TECH-001` Categorization)

Every remaining legacy reference found at HEAD (`f9860ef`) is categorized into the 7 `TECH-001` categories:

### 3.1 Required Historical Reference
- `migrations/versions/001`–`015` (historical Alembic migration chain referencing `users` table creation, backfill, and drop).
- `app/models/identity.py:108` (historical comment explaining `space_memberships.id` preserved `users.id` 1:1).
- Historical persisted `Event.payload` rows written prior to `f9860ef` containing `owner_user_id` or `assigned_to` UUIDs (append-only, never mutated).

### 3.2 Temporary Migration Compatibility
- `app/schemas/events.py:44, 65` (`SpaceOwnershipInitializedPayload.owner_user_id`, `UserSubjectMigratedPayload.user_id`) — retain read compatibility; stop emitting legacy key names where safe or document alias.
- `app/api/tasks/definitions.py` & `app/api/tasks/executions.py` non-space-scoped legacy `/api/tasks/*` and `/api/rewards/*` alias routes (`app/api/tasks/common.py:116-126`).
- `app/services/identity_service.py:220-336` (`audit_legacy_identities` — broken for pre-`011` DBs after `f9860ef`; needs pre-`011` raw-SQL audit mode in `WP-07`).

### 3.3 Active Authentication Dependency (Security-Critical — Remediate in `WP-01`)
- `app/core/auth.py:93-133, 258-264, 313-318, 336-341` (`_resolve_by_uuid()` fallback active in **production proxy mode** — **P0 `BUG-005`**, remove from production per `DEC-006`).
- `app/core/auth.py:24, 271-278, 344-352` (`PRP_ALLOW_LEGACY_EMAIL_AUTH` unscoped email lookup without `identity_provider` filter — **P0 `BUG-005`**, scope to provider and disable by default).
- `app/api/spaces.py:76-89` (fallback to `get_current_actor()` when `get_current_account()` returns `None` — routes `GET /api/spaces` into `_resolve_by_uuid()`).

### 3.4 Active Authorization Dependency
- `app/core/authorization.py:94`, `app/core/auth.py:371-372`, `app/core/module_registry.py:248`: `g.current_user` holds `SpaceMembership` alongside `g.current_membership` (alias maintained for existing route handlers; safe to unify gradually after `g.current_membership` adoption).

### 3.5 Domain Participation Dependency (Validation-Bypass Risk — Remediate in `WP-03`)
- `app/schemas/tasks.py:193, 237, 292, 294, 322, 345, 353, 356, 401, 410, 433` (`default_assignee_id`, `last_assigned_member_id`, `member_id`, `assigned_to`, `assigned_to_email`).
- `app/services/tasks/common.py:65, 83-91, 213-220` (`_validate_space_foreign_keys` accepts `REVOKED` memberships — root cause of `BUG-010`).
- `app/services/identity_service.py:177-190` (`get_linked_profile_id_for_membership` returns `ARCHIVED`/`EXPIRED`/`ERASED` profiles — root cause of `BUG-010`).
- `app/services/tasks/definitions.py:46, 68-72, 202, 218-224`, `app/services/tasks/executions.py:39, 56-59, 234, 271-288, 574, 591, 601-607, 629-635, 653, 672-690`, `app/services/quest_service.py:237-249, 263` — MUST normalize legacy `member_id`/`assigned_to`/`default_assignee_id` through `validate_active_profile()` + active membership check before domain logic.
- `app/api/tasks/common.py:336-353` (runs 2 extra DB queries per `TaskDefinition` solely to populate legacy `default_assignee_id`/`last_assigned_member_id`).

### 3.6 Frontend Compatibility Dependency (Remediate in `WP-06`)
- `frontend/src/types/identity.ts:17, 22` (`actor_id` required while `profile_id`/`membership_id` optional; `email` typed non-nullable).
- `frontend/src/types/tasks.ts:77, 79, 96, 99, 139, 180, 199, 224, 235` (legacy `member_id`/`assigned_to`/`default_assignee_id`; `TaskCompletePayload` missing `beneficiary_profile_id`).
- `frontend/src/api/tasks.ts:233, 243` (`redeemRewards` prioritizes legacy `memberId` over `memberProfileId`).
- `frontend/src/App.tsx:147, 663-666`, `frontend/src/features/tasks/TaskDefinitionModal.tsx:132, 629, 632`, `frontend/src/features/tasks/TaskReadyTab.tsx:75, 108-110`, `frontend/src/components/RewardsPanel.tsx:175, 177, 193-194, 408-409`, `frontend/src/features/people/PeopleManagementModal.tsx:609`.

### 3.7 Safe Removal Candidates (Low-Risk Cleanup)
- Stale docstrings: `app/services/membership_service.py:145` ("keeps legacy `users` shadow row in sync"), `app/api/spaces.py:57` ("or legacy User"), `app/services/tasks/common.py:161-163` ("falling back to legacy non-VIEWER `User`s").
- Dead variable `prof_by_mem_id` in `app/api/tasks/executions.py:438`.
- Unused `UserSubjectMigratedPayload` check in `app/schemas/events.py:65` (verify test usage before removal).
- Rename/clarify `audit_legacy_identities` dict keys `"total_users"` / `"null_subject_users"` (`app/services/identity_service.py:327, 330`) only if no external CLI consumers depend on them (or add canonical keys alongside).

---

## 4. Controlled Migration Toward Authoritative Contracts

1. **WP-01:** Eliminate active auth fallbacks (`_resolve_by_uuid` in prod, unscoped email lookup).
2. **WP-02:** Enforce bidirectional `OD-18` provenance and stop profile recreation on unlinked/erased memberships.
3. **WP-03:** Normalize ALL domain legacy ID inputs (`member_id`, `assigned_to`, `default_assignee_id`) through a single `resolve_active_participation_profile()` helper so legacy and canonical IDs produce identical authorization and validation outcomes.
4. **WP-06:** Migrate all frontend selectors, completion modals, reward redemptions, and People UI checks to canonical `profile_id` / `beneficiary_profile_id` / `member_profile_id`, keeping legacy fields strictly read-only optional fallbacks until deprecated.
5. **No destructive schema cleanup** during `STAB-01`.
