# 06 — Incremental Migration Strategy (Revised — `D6`)

- **Document status:** Discovery Deliverable (Revised Migration Design — **NO Migrations Created or Executed**)
- **Baseline:** Post-Track A Platform Hardening, Alembic revision `010_space_modules`
- **Related:** [01_EXISTING_IDENTITY_DEPENDENCIES.md](./01_EXISTING_IDENTITY_DEPENDENCIES.md), [02_CONCEPTUAL_DOMAIN_MODEL.md](./02_CONCEPTUAL_DOMAIN_MODEL.md), [04_PRIVACY_AND_EVENT_BOUNDARIES.md](./04_PRIVACY_AND_EVENT_BOUNDARIES.md), [09_OPEN_DECISIONS_AND_RISKS.md](./09_OPEN_DECISIONS_AND_RISKS.md)

---

## 1. Core Migration Invariants (Retained)

**[Proposal]**
1. **Preserve legacy `users.id` 1:1 as `space_memberships.id`:** Zero value rewriting of immutable `events.actor_id` or the 6 creator/uploader columns (`created_by`, `completed_by`, `uploaded_by`).
2. **Generate fresh, distinct UUIDs for `user_accounts.id` and `member_profiles.id`:** Prevents actor-vs-profile ID-aliasing bugs.
3. **Never auto-merge identities based on `email` or username.**
4. **Strict API Field Semantic Hygiene:**
   - **NEVER** silently change the semantic meaning of existing identifier fields (e.g., do not silently return a `MemberProfile.id` in a field historically documented as `users.id` without an explicit new field or versioned transition contract).
   - **NEVER** populate fields named `*_email` (`assigned_to_email`, `member_email`) with `display_name`! Introduce explicit new fields (`assigned_profile_id`, `assigned_display_name`, `beneficiary_profile_id`, `member_display_name`) cleanly.

---

## 2. Comparing Migration Execution Approaches (`OD-13`)

Zero downtime is **NOT** an assumed product requirement for PRP's current self-hosted household deployment model. Two Expand–Migrate–Contract variants are evaluated:

| Criterion | **Option A: Expand–Migrate–Contract with Prolonged Transitional Dual-Write** | **Option B: Expand–Migrate–Contract in a Controlled Maintenance Window (RECOMMENDED)** |
|---|---|---|
| **Deployment assumptions** | Multi-node rolling blue/green SaaS fleet with zero-downtime SLA. | Single self-hosted Docker Compose / Proxmox LXC installation (`docker-compose.prod.yml`) with 1–50 household users. |
| **Number of installations** | Designed for dozens/hundreds of concurrent live tenants. | 1 primary self-hosted instance (plus local dev instances). |
| **Downtime requirements** | Zero downtime required. | **Brief planned maintenance window (2–5 minutes)** (`docker compose stop prp-app`, backup, migrate, verify, `start prp-app`) is completely acceptable. |
| **Data volume** | Large multi-million-row tables requiring batched background backfills. | Small household dataset (tens of Spaces/Users, hundreds to low thousands of Events/Items/Tasks) — backfill completes in `< 1 second`! |
| **External API consumers** | External third-party API clients pinned to legacy contracts. | **Single first-party React SPA bundled in the same Docker image (`Dockerfile`)** — backend and frontend deploy atomically together! |
| **Transaction safety** | High risk of partial dual-write drift, split-brain bugs, and inconsistent reads between `users` and `space_memberships`. | **Atomic, clean cutover** inside one verified maintenance window with zero dual-write drift! |
| **Compatibility complexity** | High: must maintain dual-write code paths, bidirectional sync, and legacy shims across multiple releases. | **Low:** Expand (`011`), Backfill (`012`), and Cutover (`013`) run deterministically while `prp-app` is stopped; Contract (`014`) drops legacy `users` in a follow-up cleanup release after soak verification. |
| **Recovery complexity** | Complex partial-state reconciliation if dual-write fails mid-release. | **Simple & deterministic:** Pre-window verified `backup_db.sh --once` `.dump` + media tarball -> instant full restore via `pg_restore` if any post-migration check fails! |
| **Operational capacity** | Heavy engineering & QA burden for a solo/small team. | Matches PRP's actual operational capacity cleanly. |

**Recommendation (`OD-13`):** Adopt **Option B (Controlled Maintenance-Window Expand–Migrate–Contract without prolonged dual-write)**, keeping Expand (`011`), Backfill (`012`), Cutover (`013`), and Contract (`014`) as separate, auditable Alembic revisions while avoiding error-prone runtime dual-write complexity.

---

## 3. Pre-Flight Validation Requirements (Mandatory Before Migration)

Before running `011`–`013` in any environment, a read-only pre-flight audit script (`PPL-010`) MUST validate and report:
1. **Cross-Space FK anomalies:** Any `User` where `Role.space_id != User.space_id`, any `TaskDefinition`/`TaskInstance`/`RewardLedger` referencing a `User` in a different `space_id`, or any `Event.actor_id` mismatched with `Event.space_id`.
2. **Legacy `users.subject_id IS NULL` rows:** Must be mapped explicitly via `scripts/migrate_user_identities.py` or explicitly flagged for quarantine as `REVOKED` `SpaceMembership` (`user_account_id = NULL`) + passive `MemberProfile`.
3. **Multi-Space divergent `email` values** for the same `subject_id` and synthetic `@prp.local` placeholders (`app/database.py:48,249,487`).
4. **Last-`OWNER` invariant:** Confirm every active `Space` has at least one `OWNER` with a valid `subject_id` (zero orphaned Spaces).

---

## 4. Rollback Boundary: The First Unrepresentable State

**[Proposal]** Rollback safety is **not** determined solely by which Alembic revision ran — it is determined by **when the live application writes a state that the legacy `users` schema cannot safely represent**:

| Post-Migration State | Representable in Legacy `users` Schema? | Rollback Impact |
|---|---|---|
| Passive `MemberProfile` (`membership_id IS NULL`) assigned to a task | **No** (`users.role_id` is `NOT NULL`) | Cannot downgrade without data loss or invalid FK |
| `RewardLedger` entry credited to a passive `MemberProfile` | **No** (`reward_ledger.member_id` references `users.id`) | Cannot downgrade without breaking append-only ledger |
| `REVOKED` `SpaceMembership` or `SUSPENDED` `UserAccount` | **No** (legacy `users` has no `status` column!) | Rolling back would **re-grant access** to revoked/suspended users! |
| `ERASED` `MemberProfile` (`display_name = NULL`) or deleted `UserAccount` | **No** (legacy `users.email` is `NOT NULL`) | Cannot revert erasure safely |
| Normal post-migration writes (`items`, `tasks`, `events`) after reopening traffic | Partial (data created after backup) | Restoring pre-migration backup **loses all writes made after the maintenance window opened** |

**Rollback Rule:**
- **Before reopening user traffic** (during maintenance window): Instant, zero-data-loss rollback via pre-migration verified `.dump` restore (`pg_restore`) + reverting Docker image.
- **After reopening user traffic** (once any unrepresentable state or new writes occur): **Forward-fix only**, unless the operator explicitly authorizes restoring the pre-migration backup with accepted post-window data loss! This makes verified PostgreSQL backup/restore (`PPL-001`, `PPL-002`, `OD-12`) a **mandatory gate** before production migration.

---

## 5. Verification Beyond Row Counts (Row-by-Row Historical Comparison)

**[Proposal]** Migration verification on a disposable PostgreSQL 16 copy of production data MUST go beyond aggregate row counts and balance sums:
1. **Row-by-row identity mapping verification:** For every legacy `users` row `u`, verify `space_memberships.id == u.id`, `space_memberships.space_id == u.space_id`, `space_memberships.role_id == u.role_id`, and `user_accounts.subject_id == u.subject_id` (when non-null).
2. **Row-by-row `events` integrity:** Verify `COUNT(events)`, `MIN(timestamp)`, `MAX(timestamp)`, and a deterministic checksum/sample of `(events.id, events.space_id, events.actor_id, events.event_type)` are **bit-for-bit identical** before and after migration.
3. **Row-by-row `reward_ledger` verification (`OD-10`):** For every historical `reward_ledger` row, verify `member_profile_id` maps deterministically to the exact `MemberProfile` linked to the legacy `member_id` `SpaceMembership`, AND verify per-member balances match 100%.
4. **Constraint enforcement tests:** Run negative `IntegrityError` tests on PostgreSQL 16 verifying composite `(space_id, role_id)`, `(space_id, membership_id)`, `CHECK ((status != 'ACTIVE') OR (user_account_id IS NOT NULL))`, and `reward_ledger`/`events` DB triggers.
5. **Schema drift:** `alembic check` returns zero drift on both PostgreSQL 16 and SQLite.
