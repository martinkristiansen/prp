# 09 — Open Decisions (`OD-01`–`OD-22`), Risk Register & Operational Prerequisites (Revised)

- **Document status:** Discovery Deliverable (Revised Product Owner Decision & Risk Register)
- **Baseline:** Post-Track A Platform Hardening (Alembic revision `010_space_modules`)
- **Related:** [ADR-0004](../../adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md), [10_PLATFORM_HARDENING_REPORT.md](./10_PLATFORM_HARDENING_REPORT.md), [11_PRODUCT_OWNER_REVIEW_PACK.md](./11_PRODUCT_OWNER_REVIEW_PACK.md), [12_IMPLEMENTATION_READINESS.md](./12_IMPLEMENTATION_READINESS.md)

> **Governance Rule:** ALL 22 decisions (`OD-01`–`OD-22`) were **Approved by Product Owner (2026-12-06)** alongside [ADR-0004](../../adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md). Increment 1 implementation is gated solely on green GitHub Actions PostgreSQL 16 CI + live restore verification (`OD-12`).

---

## 1. Product Owner Open Decision Register (`OD-01`–`OD-22`)

### `OD-01` — Creation Authority for Permanent Passive Profiles vs. Temporary Guests
- **Context:** Passive household members (`RESIDENT`) and short-term guests (`GUEST`) have different administrative weight.
- **Available alternatives:** (A) `OWNER`-only for both; (B) `OWNER` creates permanent `RESIDENT` profiles while `OWNER` and `MEMBER` may create bounded temporary `GUEST` profiles (`expires_at` required).
- **Recommended option:** **Option B**
- **Rationale:** Lets household adults (`MEMBER`) add dinner/weekend guests without admin bottlenecks while keeping permanent household roster control with `OWNER`.
- **Trade-offs:** Slightly wider write surface for `MEMBER`, bounded by mandatory `expires_at` TTL and zero RBAC privileges for `GUEST`.
- **Security & privacy implications:** Temporary guests created by `MEMBER` cannot gain login access (`membership_id` stays `NULL`; granting access remains `OWNER`-only).
- **Affected UX:** Frictionless guest creation from meal/task flows; clear permanent vs. guest distinction.
- **Implementation dependencies:** `PPL-021`, `PPL-040`, `PPL-052`.
- **Consequences of deferral:** Blocks Increment 2/3 permission checks on `POST /api/spaces/<id>/people`.
- **Decision status:** `Approved (Option B)`

### `OD-02` — Delegated Authority for Task Completion & Reward Redemption
- **Context:** Currently (`app/api/tasks/executions.py:188,483`), any `MEMBER` can pass any `member_id` on task completion and reward redemption. Administrative authority should not automatically imply unrestricted authority to spend another linked participant's earned points.
- **Available alternatives:** (A) Any `MEMBER` can complete/redeem for anyone (status quo); (B) Conservative delegation — `MEMBER`/`OWNER` can complete tasks for passive profiles (and optionally linked members), but **reward redemption** is allowed ONLY for self OR passive profiles (`membership_id IS NULL`), denying delegated redemption of another **linked** member's points (`403`) by default; (C) `OWNER`-only for all delegated redemptions.
- **Recommended option:** **Option B** (conservative default)
- **Rationale:** Protects linked participants' reward balances from unauthorized spending while preserving parent-for-child chore & reward workflows.
- **Trade-offs:** An `OWNER` cannot silently spend another adult's points without explicit policy expansion.
- **Security & privacy implications:** Prevents lateral privilege abuse inside shared Spaces; dual attribution (`actor_id` vs. `beneficiary_profile_id`) keeps audit trail truthful.
- **Affected UX:** Clear UX separation between "My rewards" and "Redeem for passive child profile".
- **Implementation dependencies:** `PPL-030`, `PPL-031`.
- **Consequences of deferral:** Blocks Increment 2 reward redemption authorization checks.
- **Decision status:** `Approved (Conservative: OWNER only for self & passive profiles; MEMBER for self only; delegated redemption of another linked member's points denied with 403)`

### `OD-03` — Account Linking & Claiming Mechanism for Passive Profiles
- **Context:** Passive household members (e.g., older child) may later receive an Authentik/OIDC login and claim their existing `MemberProfile`.
- **Available alternatives:** (A) Administrative account linking by `OWNER` first (`POST /people/<id>/link` to an active `SpaceMembership`), deferring self-service claim tokens; (B) Build single-use hashed claim tokens in Increment 1/3 immediately.
- **Recommended option:** **Option A**
- **Rationale:** Admin linking requires zero token-storage/expiry/brute-force infrastructure and fits small self-hosted households cleanly; claim tokens can be layered later without schema changes.
- **Trade-offs:** Requires `OWNER` to perform the one-time link action after granting membership.
- **Security & privacy implications:** Eliminates claim-token interception risk; strictly forbids silent email-based linking.
- **Affected UX:** Simple `OWNER` UI dropdown in Space People settings.
- **Implementation dependencies:** `PPL-022`, `PPL-040`.
- **Consequences of deferral:** Blocks Increment 3 linking API scope.
- **Decision status:** `Approved (Option A)`

### `OD-04` — Default `MemberProfile` Outcome on `SpaceMembership` Revocation
- **Context:** Revoking access (`SpaceMembership.status = 'REVOKED'`) is distinct from erasing or keeping a Space-local `MemberProfile`.
- **Available alternatives:** (A) Auto-unlink and keep `ACTIVE` (passive); (B) Auto-unlink and set `ARCHIVED` unconditionally; (C) Require explicit admin choice (`archive` vs. `keep_passive`), defaulting to `ARCHIVED`.
- **Recommended option:** **Option C** (explicit outcome, default `ARCHIVED`)
- **Rationale:** Prevents revoked users from lingering in active chore rotations while letting households intentionally keep a passive profile if desired.
- **Trade-offs:** Adds one boolean/enum parameter to revoke endpoint.
- **Security & privacy implications:** Ensures revoked users immediately disappear from active operational flows; access terminates immediately via `SpaceMembership.status = 'REVOKED'`.
- **Affected UX:** Clear confirmation dialog on revoke ("Revoke access & archive profile" checked by default).
- **Implementation dependencies:** `PPL-022`, `PPL-041`.
- **Consequences of deferral:** Blocks Increment 3 revoke endpoint contract.
- **Decision status:** `Approved (Option C)`

### `OD-05` — Distinguishing Account Deletion, Access Revocation & Profile Erasure
- **Context:** Account deletion (`UserAccount`), Space access revocation (`SpaceMembership`), and Space-local PII scrubbing (`MemberProfile`) have distinct legal and household effects.
- **Available alternatives:** (A) Account deletion automatically erases (`display_name = NULL`, `status = 'ERASED'`) all linked `MemberProfile`s across all Spaces; (B) Account deletion only revokes memberships and unlinks profiles (leaving archived display names); (C) Account deletion distinguishes the three operations explicitly and offers user choice (defaulting to erasing linked `MemberProfile` PII across all Spaces).
- **Recommended option:** **Option C** (default: erase linked profile PII on self-requested account deletion)
- **Rationale:** Aligns with GDPR Art. 17 expectations on account deletion while keeping Space access revocation and single-Space profile erasure cleanly separate.
- **Trade-offs:** Requires sole-`OWNER` transfer guard before account deletion can proceed (`409 Conflict`).
- **Security & privacy implications:** Severs `user_account_id` (`ON DELETE SET NULL`) and scrubs `display_name` without mutating append-only `events`/`reward_ledger`.
- **Affected UX:** Explicit, honest confirmation explaining what is erased immediately vs. what ages out of backups (`OD-20`).
- **Implementation dependencies:** `PPL-042`, `PPL-044`.
- **Consequences of deferral:** Blocks Increment 2/3 erasure & account-deletion APIs.
- **Decision status:** `Approved (Option C)`

### `OD-06` — Free-Text Duplication in Existing Non-People Immutable Records
- **Context:** Across 59 existing `emit_event` calls, user free-text (`reason`, `notes`, `original_filename`) is copied into append-only `events.payload`.
- **Available alternatives:** (A) Leave all existing non-People events unchanged (strict allowlist for new People events only); (B) Stop duplicating high-risk personal free-text (`reason`, `notes`, `original_filename`) into new immutable `events` (keeping them only on mutable domain tables) while enforcing strict allowlists on People events.
- **Recommended option:** **Option B**
- **Rationale:** Prevents future personal free-text (e.g., `"Emma sick with fever"` in task skip `reason`) from being permanently locked in append-only `events`.
- **Trade-offs:** Slightly less verbose `ActivityFeed` text for skipped tasks/redemptions unless resolved from mutable entity tables.
- **Security & privacy implications:** Substantially lowers future residual PII in append-only logs; historical events remain untouched.
- **Affected UX:** Minimal impact if `ActivityFeed` shows structured action summaries.
- **Implementation dependencies:** `PPL-005`, `PPL-023`, `PPL-032`.
- **Consequences of deferral:** New non-People mutations continue duplicating free-text into immutable `events`.
- **Decision status:** `Approved (Option B)`

### `OD-07` — External Subject Identifiers in Ownership & Identity Events
- **Context:** Track A (`PPL-005`) already removed `owner_subject_id`, `owner_email`, `email`, and `*_subject` from new ownership/identity events (`app/database.py`, `app/api/spaces.py`, `scripts/migrate_user_identities.py`) and added `subject_id`/`*_subject` to `PII_KEY_PATTERNS`.
- **Available alternatives:** (A) Retain internal pseudonymous UUIDs (`owner_user_id` -> `owner_membership_id` in Increment 1) as implemented in Track A; (B) Re-introduce raw external `subject_id` into event payloads.
- **Recommended option:** **Option A** (confirm Track A direction for `SpaceMembership.id` in Increment 1)
- **Rationale:** Prevents IdP usernames/emails configured as `subject_id` from leaking into immutable `events`.
- **Trade-offs:** External audit correlation requires joining internal UUID against `user_accounts` (while active).
- **Security & privacy implications:** Eliminates cleartext external identifier persistence in `events`.
- **Affected UX:** None (internal audit schema only).
- **Implementation dependencies:** `PPL-005` (done in Track A), `PPL-020`, `PPL-023`.
- **Consequences of deferral:** Confirming formalizes the Increment 1 `SpaceMembership` event schema.
- **Decision status:** `Approved (Option A)`

### `OD-08` — Email & Subject Visibility Across Space Roles
- **Context:** Currently `GET /rewards/summary` (`app/api/tasks/executions.py:422-431`) returns every member's `email` and `subject_id` to any `space:read` user (including `VIEWER`s).
- **Available alternatives:** (A) Continue exposing `email` to all Space members; (B) Minimize `email` visibility strictly to self (`GET /api/auth/me`) and `OWNER` admin membership endpoints (`app/api/memberships.py`), hiding `email` and `subject_id` from all general directory, task, and reward responses.
- **Recommended option:** **Option B**
- **Rationale:** Data minimization (GDPR Art. 5(1)(c)); everyday household UX only needs `display_name`.
- **Trade-offs:** Requires updating frontend `RewardsPanel`/`TaskBoardView` to render `display_name` (planned in `PPL-051`).
- **Security & privacy implications:** Stops leaking `subject_id` and personal emails to `VIEWER`s and non-admin `MEMBER`s.
- **Affected UX:** Cleaner, friendlier UI showing names instead of email addresses.
- **Implementation dependencies:** `PPL-021`, `PPL-031`, `PPL-051`.
- **Consequences of deferral:** Blocks `GET /api/spaces/<id>/people` and `GET /rewards/summary` response schemas.
- **Decision status:** `Approved (Option B)`

### `OD-09` — Explicit Participation Eligibility for Task Rotations (`ROUND_ROBIN`)
- **Context:** Track A (`PPL-006`) fixed the immediate defect of rotating `VIEWER`s into `ROUND_ROBIN` chores, but RBAC role alone cannot express whether a passive child or specific adult should participate in chore rotations.
- **Available alternatives:** (A) Derive rotation eligibility solely from `profile_kind == 'RESIDENT'` + non-`VIEWER`; (B) Add explicit `eligible_for_rotation: bool` on `MemberProfile` (default `True` for non-`VIEWER` `RESIDENT`, `False` for `VIEWER` & `GUEST`); (C) Per-task participant groups in Increment 2.
- **Recommended option:** **Option B** (with Option C noted as a clean future extension)
- **Rationale:** Decouples chore participation from RBAC without over-engineering per-task groups in Increment 2.
- **Trade-offs:** One additional boolean column on `member_profiles`.
- **Security & privacy implications:** None (strictly operational metadata; grants zero API capabilities).
- **Affected UX:** Lets households opt a toddler or visiting relative out of automatic chore rotation cleanly.
- **Implementation dependencies:** `PPL-011`, `PPL-030`, `PPL-052`.
- **Consequences of deferral:** Blocks `member_profiles` column list in `011` and `ROUND_ROBIN` query in `PPL-030`.
- **Decision status:** `Approved (Option B)`

### `OD-10` — `RewardLedger` Structural Backfill Strategy
- **Context:** `reward_ledger.member_id` is currently `NOT NULL` FK `users.id` with ORM-only append-only listeners (zero DB triggers).
- **Available alternatives:** (A) Controlled one-time structural SQL backfill (`012`) populating `member_profile_id` from `space_memberships -> member_profiles`, verified row-by-row, followed by `NOT NULL` + PostgreSQL/SQLite append-only DB triggers in `013`; (B) Permanent zero-update coalesced dual-column read.
- **Recommended option:** **Option A**
- **Rationale:** Yields a clean single-column `member_profile_id` with full DB-level immutability triggers afterward.
- **Trade-offs:** Requires one controlled migration-time SQL `UPDATE` before DB triggers are attached (historical point values/reasons remain 100% untouched).
- **Security & privacy implications:** Preserves reward integrity and closes the missing DB-trigger gap on `reward_ledger`.
- **Affected UX:** None.
- **Implementation dependencies:** `PPL-012`, `PPL-032`, `PPL-060`.
- **Consequences of deferral:** Blocks `012`/`013` migration design.
- **Decision status:** `Approved (Option A)`

### `OD-11` — Automatic Default `OWNER` `MemberProfile` Creation
- **Context:** Single-user self-hosted deployments should remain zero-friction (`Capture first`).
- **Available alternatives:** (A) Automatically create a linked `MemberProfile` for the `OWNER` during `bootstrap_production_database`, `bootstrap_database`, and `POST /api/spaces`; (B) Require explicit manual profile creation after Space creation.
- **Recommended option:** **Option A**
- **Rationale:** Preserves instant usability for single-user Spaces without extra onboarding screens.
- **Trade-offs:** Default seeded `display_name` (e.g., `"Owner"` or email local-part) may be renamed by the user later.
- **Security & privacy implications:** Avoids exposing `@prp.local` synthetic emails as display names.
- **Affected UX:** Zero onboarding friction.
- **Implementation dependencies:** `PPL-020`.
- **Consequences of deferral:** Blocks `POST /api/spaces` and bootstrap behavior in Increment 1.
- **Decision status:** `Approved (Option A)`

### `OD-12` — Verified Operational Readiness Gate Before Production Identity Migration
- **Context:** Phase 3 (`013`) cutover and post-migration passive profiles cannot be downgraded via Alembic; rollback requires restoring a verified PostgreSQL backup.
- **Available alternatives:** (A) Require live PostgreSQL 16 CI (`PPL-003`), disposable PostgreSQL restore verification (`PPL-002`), and `backup_db.sh` verification (`PPL-001`) BEFORE production Increment 1 migration; (B) Proceed with SQLite-only verification.
- **Recommended option:** **Option A**
- **Rationale:** Eliminates catastrophic data-loss risk during irreversible identity migration.
- **Trade-offs:** Requires running CI / staging PostgreSQL 16 verification before production rollout.
- **Security & privacy implications:** Protects household data integrity and disaster recovery.
- **Affected UX:** None.
- **Implementation dependencies:** `PPL-001`, `PPL-002`, `PPL-003`, `PPL-013`.
- **Consequences of deferral:** Unacceptable production migration risk.
- **Decision status:** `Approved (Option A — satisfied via GitHub Actions PostgreSQL 16 CI + live backup/restore verification in the absence of a separate production environment)`

### `OD-13` — Migration & Maintenance-Window Strategy
- **Context:** PRP is currently a single self-hosted Docker Compose deployment with a bundled first-party SPA (`Dockerfile`).
- **Available alternatives:** (A) Expand–Migrate–Contract with prolonged runtime dual-write across multiple releases; (B) Expand–Migrate–Contract executed within a brief controlled maintenance window (2–5 min `prp-app` stop, backup, `011`–`013`, row-by-row verify, start), dropping legacy `users` in `014` after soak.
- **Recommended option:** **Option B**
- **Rationale:** Zero downtime is not a current product requirement; Option B eliminates dual-write split-brain bugs and dramatically reduces complexity and rollback ambiguity.
- **Trade-offs:** Brief planned maintenance window during the Increment 1 upgrade.
- **Security & privacy implications:** Atomic cutover eliminates transitional auth/ACL inconsistency between legacy `users` and `space_memberships`.
- **Affected UX:** 2–5 minutes of scheduled maintenance during upgrade.
- **Implementation dependencies:** `PPL-011`, `PPL-012`, `PPL-013`, `OD-12`.
- **Consequences of deferral:** Blocks whether `PPL-011`–`PPL-020` must build dual-write compatibility code.
- **Decision status:** `Approved (Option B)`

### `OD-14` — Account Provisioning & Trusted Identity Provider Contract
- **Context:** `UserAccount` requires an explicit `identity_provider` namespace and clear rules for first login, 0-membership accounts, and suspension/reactivation.
- **Available alternatives:** (A) Fail-closed provisioning (accounts created only via bootstrap or `OWNER` invitation; unrecognized subjects get `401`; 0-membership accounts get empty Spaces list); (B) Auto-provision `UserAccount` on first valid proxy-authenticated request (with 0 Spaces and optional ability to `POST /api/spaces`).
- **Recommended option:** **Option A** (fail-closed by default, with optional explicit `PRP_ALLOW_SELF_PROVISION=1` opt-in for future multi-tenant/SaaS)
- **Rationale:** Preserves PRP's fail-closed security posture (`app/core/auth.py:180-186`) for self-hosted household deployments.
- **Trade-offs:** `OWNER` must pre-register/invite new household members before their first login.
- **Security & privacy implications:** Prevents any user in a shared Authentik directory from silently creating PRP accounts or Spaces without authorization.
- **Affected UX:** Clean `401` / "Ask your Space owner to add you" guidance.
- **Implementation dependencies:** `PPL-014`, `PPL-020`, `PPL-025`.
- **Consequences of deferral:** Blocks `app/core/auth.py` rewrite in Increment 1.
- **Decision status:** `Approved (Option A)`

### `OD-15` — System-Generated Event Attribution
- **Context:** `Event.actor_id` is currently `NOT NULL` FK `users.id`. Automated operations (e.g., `promote_due_scheduled_instances` at `app/services/tasks/chaining.py:122-152` or future scheduled expiry) must never use fake/synthetic human users.
- **Available alternatives:** (A) Add `actor_type IN ('USER', 'SYSTEM')` with nullable `actor_id` (`CHECK ((actor_type = 'USER' AND actor_id IS NOT NULL) OR (actor_type = 'SYSTEM' AND actor_id IS NULL))`); (B) Avoid background event-emitting mutations altogether by performing lazy validation-time evaluation (`OD-21`) and attributing user-triggered promotions to the triggering user.
- **Recommended option:** **Option B** for Increments 1–3, adopting **Option A** only when a true background worker is introduced (`PPL-043`).
- **Rationale:** Keeps `events` schema untouched in Increment 1 while strictly forbidding synthetic system user accounts.
- **Trade-offs:** Automatic time-based transitions are evaluated lazily rather than producing background audit rows.
- **Security & privacy implications:** Zero fake/synthetic user accounts in `users`/`space_memberships`.
- **Affected UX:** Seamless (no stale expired guests shown).
- **Implementation dependencies:** `PPL-043`, `OD-21`.
- **Consequences of deferral:** Must be decided before adding any cron/background event emitter.
- **Decision status:** `Approved (Option B for Increments 1–3; Option A only if a true background worker is added)`

### `OD-16` — Cross-Module Lifecycle Integration Contract
- **Context:** When a `MemberProfile` is archived or erased, `tasks` (and future `food`) must clear mutable pointers without `people_service` directly owning domain internals.
- **Available alternatives:** (A) Synchronous in-process `ProfileLifecycleHook` protocol/registry inside the modular monolith (same DB transaction); (B) Async event bus / message queue; (C) Direct imports from `people_service` into every domain service.
- **Recommended option:** **Option A**
- **Rationale:** Preserves modular monolith boundaries and single-transaction atomicity without introducing broker/eventual-consistency complexity.
- **Trade-offs:** Hooks execute synchronously within the HTTP request transaction (trivial latency for household data sizes).
- **Security & privacy implications:** Guarantees profile erasure and task unassignment commit or roll back atomically.
- **Affected UX:** Immediate consistency after archive/erase.
- **Implementation dependencies:** `PPL-024`, `PPL-041`, `PPL-042`.
- **Consequences of deferral:** Blocks Increment 2 lifecycle implementation.
- **Decision status:** `Approved (Option A)`

### `OD-17` — `RewardLedger` Free-Text & Reason-Code Strategy
- **Context:** `reward_ledger.reason` (`app/models/tasks.py:320`) currently stores free-text strings (e.g., `"Ice cream for Anna"`). Once DB-level append-only triggers are added to `reward_ledger` (`PPL-060`), free-text PII in `reason` becomes permanently immutable.
- **Available alternatives:** (A) Keep free-text `reason` as-is and add DB triggers; (B) Add structured `reason_code` (`TASK_COMPLETED`, `QUEST_CLAIMED`, `REWARD_REDEEMED`) + optional short non-PII `reason_note` (with UI guidance not to enter personal data) **before** installing DB triggers.
- **Recommended option:** **Option B**
- **Rationale:** Cleanly separates machine-readable audit classification from optional user labels before locking the table with DB triggers.
- **Trade-offs:** Minor schema addition in `011`/`012` (`reason_code`) and frontend rendering adjustment.
- **Security & privacy implications:** Reduces accidental PII lock-in inside immutable `reward_ledger`.
- **Affected UX:** Consistent localized reward descriptions in `RewardsPanel`.
- **Implementation dependencies:** `PPL-032`, `PPL-060`.
- **Consequences of deferral:** Harder to restructure after `reward_ledger` DB triggers are installed.
- **Decision status:** `Approved (Option B)`

### `OD-18` — Historical Actor Resolution & Relinking Policy
- **Context:** If `SpaceMembership M1` (Person A) is unlinked from `MemberProfile P1` and later linked to a different `MemberProfile P2`, dynamic resolution of `Event.actor_id = M1` would silently re-attribute Person A's past actions to Person B!
- **Available alternatives:** (A) Forbid relinking an unlinked `SpaceMembership` to a **different** `MemberProfile` (one-human-per-membership lifetime invariant; unlinked/erased memberships resolve to `"Former member"` / `"Tidligere medlem"`); (B) Store immutable `actor_display_snapshot` on `events` (violates `ADR-0003` D4!).
- **Recommended option:** **Option A**
- **Rationale:** Preserves both `ADR-0003` D4 (zero cleartext names in `events`) and truthful historical attribution.
- **Trade-offs:** Re-using an old membership row for a different person is disallowed (admin simply creates a new membership for the new person).
- **Security & privacy implications:** Prevents audit-trail falsification and cross-person attribution errors.
- **Affected UX:** Clear `"Former member"` / `"Tidligere medlem"` label for departed actors in `ActivityFeed`.
- **Implementation dependencies:** `PPL-040`, `PPL-045`.
- **Consequences of deferral:** Blocks safe unlink/link contract in Increment 3.
- **Decision status:** `Approved (Option A)`

### `OD-19` — Concurrency & Idempotency Requirements
- **Context:** Track A added bounded atomic conditional `UPDATE` on `complete_task_instance`/`skip_task_instance` and PG `with_for_update()` locks on `redeem_rewards`, `claim_quest`, `transfer_space_ownership`, and `bootstrap_production_database`.
- **Available alternatives:** (A) Retain Track A DB-level locks + add multi-connection PostgreSQL concurrency tests for People/Membership (`PPL-033`, `PPL-044`); (B) Also introduce client-supplied `Idempotency-Key` headers across all mutating APIs.
- **Recommended option:** **Option A** (evaluate `Idempotency-Key` only if mobile offline queues expand beyond procurement)
- **Rationale:** Row locks + conditional `UPDATE` eliminate double-spend/double-completion/last-`OWNER` races without new header infrastructure.
- **Trade-offs:** Retried network requests receive `400`/`409` on second attempt rather than cached `200`.
- **Security & privacy implications:** Prevents race-based reward inflation and last-`OWNER` lockout.
- **Affected UX:** Existing frontend modals already guard against double submission (`UX-3`).
- **Implementation dependencies:** `PPL-033`, `PPL-044`.
- **Consequences of deferral:** Multi-connection PG concurrency remains unverified until PG CI runs.
- **Decision status:** `Approved (Option A)`

### `OD-20` — Legacy Personal Data, Retention & Backup Handling
- **Context:** Pre-Track-A `events` may contain `owner_email`/`email` (masked on read), backups retain data for `14` days, and shared household free-text/photos may mention people.
- **Available alternatives:** (A) Retain immutable legacy `events` with read-time redaction, document `14`-day backup retention expiry, and separate self-service JSON export from formal DSAR handling; (B) Attempt destructive historical `events` rewriting (violates Core Invariant #2).
- **Recommended option:** **Option A**
- **Rationale:** Preserves append-only integrity while providing honest, transparent operational privacy boundaries.
- **Trade-offs:** Erased data persists in backups for up to `BACKUP_RETENTION_DAYS` (`14` days).
- **Security & privacy implications:** Honest GDPR posture without false compliance claims.
- **Affected UX:** Clear retention note in Export/Erase UI dialogs.
- **Implementation dependencies:** `PPL-042`, `PPL-046`.
- **Consequences of deferral:** Leaves operator DSAR/retention expectations undocumented.
- **Decision status:** `Approved (Option A)`

### `OD-21` — Guest Participation vs. Guest Access Expiration
- **Context:** A `GUEST` `MemberProfile` can be passive (`membership_id IS NULL`) or linked to a temporary `SpaceMembership`.
- **Available alternatives:** (A) Lazy validation-time expiration (`expires_at <= now()` enforced on read, pickers, assignment, and `authorize_space_access`) — zero background cron required; (B) Scheduled background job mutating `status = 'EXPIRED'` and revoking linked memberships (requires `OD-15`).
- **Recommended option:** **Option A**
- **Rationale:** Immediate, exact expiry enforcement with zero background worker or synthetic-actor complexity.
- **Trade-offs:** `status` column stays `'ACTIVE'` until an `OWNER` archives/renews it, while effective status is `'EXPIRED'`.
- **Security & privacy implications:** Temporary guest access terminates at the exact second `expires_at` passes.
- **Affected UX:** UI displays `"Expired"` badge cleanly and hides expired guests from active pickers.
- **Implementation dependencies:** `PPL-040`, `OD-15`.
- **Consequences of deferral:** Blocks Increment 3 guest expiry implementation.
- **Decision status:** `Approved (Option A)`

### `OD-22` — Disabled-Module Mutation & Maintenance Semantics
- **Context:** Track A (`PPL-009`) fixed unambiguous disabled-module leaks (`maybe_create_restock_suggestion`, `items.py` template domain, `containers.py` domain filter, `integrations.py` inventory check), leaving two ambiguous cross-module workflows undecided.
- **Available alternatives:**
  - *For `tasks` consumable deduction when `inventory`/`food` disabled:* (A) Skip deduction cleanly; (B) Still deduct physical stock; (C) Block task completion (`403 MODULE_DISABLED`).
  - *For `procurement` `auto_receive=True` when `inventory`/`food` disabled:* (A) Leave items `PURCHASED` without inventory receipt; (B) Reject `auto_receive=True` with `403 MODULE_DISABLED`.
  - *For mandatory profile lifecycle maintenance (archive/erase):* Always execute DB cleanup hooks even when optional module is disabled (`OD-16`).
- **Recommended option:** **Skip deduction / leave `PURCHASED` (Option A for both automated cross-module writes), while mandatory privacy/lifecycle maintenance always runs.**
- **Rationale:** Prevents a disabled module from breaking an enabled module's primary workflow while stopping silent writes into disabled domains.
- **Trade-offs:** Physical stock is not updated while `inventory`/`food` is intentionally turned off.
- **Security & privacy implications:** Strict respect for disabled-module boundaries without blocking privacy erasure.
- **Affected UX:** Optional toast hint if auto-receive was skipped because Inventory/Food is disabled.
- **Implementation dependencies:** `PPL-009` follow-up, `PPL-024`.
- **Consequences of deferral:** Current behavior continues deducting/receiving into disabled `inventory`/`food` domains.
- **Decision status:** `Approved (Option A — skip cross-module automated writes while disabled; mandatory lifecycle cleanup always runs)`

---

## 2. Updated Risk & Operational Prerequisites Summary

- **Risks Resolved in Track A (Local Verification Complete):** Direct `Event(...)` PII bypasses (`R-01`), AST audit blind spots (`R-02` significantly narrowed), SQLite FK blind spot in tests (`R-04` SQLite side), actor/beneficiary conflation in `complete_task_instance` (`R-06`), auth ordering & role scoping, `ROUND_ROBIN` `VIEWER` inclusion, frontend fail-open loading (`R-09`), and `backup_db.sh` `pg_dump | gzip` pipe-masking defect (local stub verification).
- **Remaining Unresolved Risks & Operational Gates (NOT Declared Resolved):**
  1. **Live PostgreSQL 16 backup & restore execution (`PPL-002`):** Scripts (`backup_db.sh`, `verify_restore.sh`) and CI steps are implemented, but **live PostgreSQL 16 execution has not been run yet** (Docker/PostgreSQL unavailable on this workstation).
  2. **PostgreSQL 16 CI execution (`PPL-003`):** `.github/workflows/ci.yml` is configured, **not yet executed on GitHub Actions**.
  3. **Browser smoke CI execution (`PPL-004`):** `scripts/e2e_smoke_suite.py` passed `7/7` locally, **not yet executed on GitHub Actions**.
  4. **`reward_ledger` DB-level append-only triggers (`R-03`):** Still ORM-only until `PPL-060` (after `OD-10` & `OD-17`).
  5. **Legacy `users.subject_id IS NULL` & frontend `/rewards/summary` coupling (`R-05`, `R-07`):** Require Increment 1 (`PPL-010`, `PPL-050`).
