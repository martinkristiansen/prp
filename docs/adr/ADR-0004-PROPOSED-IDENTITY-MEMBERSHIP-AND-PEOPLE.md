# ADR-0004 — Separating Authentication Identity, Space Membership, and MemberProfile (People Foundations — Revised)

> **STATUS: Accepted (2026-12-06)**  
> Product Owner approved `ADR-0004` and resolved `OD-01` through `OD-22` on 2026-12-06. Increment 1 implementation is gated solely on green GitHub Actions PostgreSQL 16 CI + live restore verification (`OD-12`).

- **Status:** `Accepted`
- **Date:** 2026-12-06 *(Revised after Independent Architecture Review & Track A Platform Hardening)*
- **Decision owners:** PRP Product Owner / Maintainers
- **Baseline:** Post-Track A Platform Hardening on top of `bfeac6f`, Alembic revision `010_space_modules`, [ADR-0003](./ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md)
- **Discovery & Review Package:**
  - [01_EXISTING_IDENTITY_DEPENDENCIES.md](../discovery/member-profile/01_EXISTING_IDENTITY_DEPENDENCIES.md)
  - [02_CONCEPTUAL_DOMAIN_MODEL.md](../discovery/member-profile/02_CONCEPTUAL_DOMAIN_MODEL.md)
  - [03_AUTHORIZATION_AND_DELEGATION.md](../discovery/member-profile/03_AUTHORIZATION_AND_DELEGATION.md)
  - [04_PRIVACY_AND_EVENT_BOUNDARIES.md](../discovery/member-profile/04_PRIVACY_AND_EVENT_BOUNDARIES.md)
  - [05_PROFILE_LIFECYCLE.md](../discovery/member-profile/05_PROFILE_LIFECYCLE.md)
  - [06_MIGRATION_STRATEGY.md](../discovery/member-profile/06_MIGRATION_STRATEGY.md)
  - [07_PEOPLE_FOUNDATIONS_SCOPE.md](../discovery/member-profile/07_PEOPLE_FOUNDATIONS_SCOPE.md)
  - [08_IMPLEMENTATION_BACKLOG.md](../discovery/member-profile/08_IMPLEMENTATION_BACKLOG.md)
  - [09_OPEN_DECISIONS_AND_RISKS.md](../discovery/member-profile/09_OPEN_DECISIONS_AND_RISKS.md)
  - [10_PLATFORM_HARDENING_REPORT.md](../discovery/member-profile/10_PLATFORM_HARDENING_REPORT.md)
  - [11_PRODUCT_OWNER_REVIEW_PACK.md](../discovery/member-profile/11_PRODUCT_OWNER_REVIEW_PACK.md)
  - [12_IMPLEMENTATION_READINESS.md](../discovery/member-profile/12_IMPLEMENTATION_READINESS.md)

---

## 1. Context

Following Technical Modularization Phases 1–5 (`ADR-0003`, `bfeac6f`) and Track A Platform Hardening ([10_PLATFORM_HARDENING_REPORT.md](../discovery/member-profile/10_PLATFORM_HARDENING_REPORT.md)), PRP's existing platform has hardened backup/recovery, strict `401 -> 404 -> 403 -> 403 MODULE_DISABLED` authorization ordering, Space-scoped `Role` enforcement, actor-vs-beneficiary separation on `complete_task_instance`, closure of direct `Event(...)` PII bypasses, concurrency guards, and SQLite FK enforcement.

However, the underlying Space-scoped `users` table (`app/models/identity.py:37-50`) still conflates instance-level authentication, Space authorization, authenticated actor attribution, household participation, and reward beneficiary attribution — preventing passive household members (children, partners without logins) and temporary guests from participating, coupling the frontend member directory to the optional `tasks` module (`GET /rewards/summary`), and exposing raw `email`/`subject_id` in daily UI.

---

## 2. Proposed Decisions (`D1`–`D7` Revised)

### D1 — Three-Entity Separation & Trusted Identity Provider Contract
Separate `users` into:
1. **`UserAccount` (`user_accounts`)** — Instance-level authentication identity (**explicit, isolated exception to `SpaceScopedMixin`**). Distinguishes the **trusted identity provider namespace** (`identity_provider`, server-configured via `PRP_IDENTITY_PROVIDER`, e.g., `authentik-prod` / `dev-local`) from the **proxy transport boundary** (`X-PRP-Proxy-Secret`). Uniqueness is standardized strictly on composite partial unique index `(identity_provider, subject_id) WHERE subject_id IS NOT NULL`. Supports `status IN ('ACTIVE', 'SUSPENDED', 'ERASED')`, nullable contact `email` (eliminating `@prp.local` hacks), fail-closed first-login provisioning (`OD-14`), and zero silent email/username merging.
2. **`SpaceMembership` (`space_memberships`)** — Space-scoped (`SpaceScopedMixin`) access & RBAC authorization (`role_id -> roles.id`), `status IN ('ACTIVE', 'REVOKED')`, nullable `user_account_id` (`ON DELETE SET NULL`), preserving legacy `users.id` 1:1.
3. **`MemberProfile` (`member_profiles`)** — Space-scoped (`SpaceScopedMixin`) human participant independent of login capability (`display_name`, `profile_kind IN ('RESIDENT', 'GUEST')`, optional descriptive `household_role`, `status IN ('ACTIVE', 'ARCHIVED', 'EXPIRED', 'ERASED')`, `expires_at`, optional `membership_id`).

### D2 — Referential Integrity & Composite Space-Scoped Foreign Keys
- `MemberProfile.membership_id` links `0..1` to `SpaceMembership.id` (NOT directly to `UserAccount.id`), enforced by composite Space-scoped FK `(space_id, membership_id) REFERENCES space_memberships(space_id, id) ON DELETE RESTRICT` (using `MATCH SIMPLE` nullable semantics; avoiding naive composite `ON DELETE SET NULL` which fails on `NOT NULL space_id`, since `space_memberships` are never hard-deleted).
- Enforce supporting `UNIQUE (space_id, id)` on `roles`, `space_memberships`, and `member_profiles`, composite FK `(space_id, role_id) REFERENCES roles(space_id, id)`, partial unique index on `(space_id, membership_id) WHERE membership_id IS NOT NULL`, and `CHECK ((status != 'ACTIVE') OR (user_account_id IS NOT NULL))`.

### D3 — Core Minimal `people` Platform & Synchronous Lifecycle Hooks
- Minimal `people` directory (`GET /api/spaces/<id>/people`) belongs to `CORE_PLATFORM_MODULES` (always active, decoupling member resolution from `tasks`), while **keeping single-user UI calm and zero-friction** (People management tucked in Space settings; auto-created default `OWNER` profile per `OD-11`).
- Extended person features remain optional and deferred.
- Define a minimal **synchronous in-process `ProfileLifecycleHook` contract** (`OD-16`, no message bus or plugin framework) so `people_service` never owns domain internals of `tasks`, `food`, `procurement`, or future `economy`.

### D4 — Four-Layer Authority, Conservative Delegation & Truthful Attribution
- Preserve `OWNER`, `MEMBER`, and `VIEWER` RBAC roles unchanged. Separate authentication identity, Space authorization, domain participation (`OD-09` explicit rotation eligibility), and delegated authority.
- **Conservative reward redemption default (`OD-02` — Approved):** Management/write authority does not automatically imply unrestricted authority to spend another linked participant's earned points. `OWNER` may redeem rewards for self and passive (`membership_id IS NULL`) profiles; `MEMBER` may redeem for self only; neither `OWNER` nor `MEMBER` may redeem on behalf of another linked member (`403`).
- **Dual attribution:** `Event.actor_id` and creator FKs ALWAYS record the authenticated caller's `SpaceMembership.id`; domain participation/rewards reference `MemberProfile.id`.
- **No synthetic human actors (`OD-15`):** Prefer lazy validation-time guest expiration (`OD-21`) over background mutations; if background events are ever needed, introduce `actor_type ('USER'/'SYSTEM')` with nullable `actor_id`.

### D5 — Privacy Hygiene, Append-Only Integrity & Historical Actor Resolution
- Retain append-only `events` and `reward_ledger` invariants; never rewrite historical records.
- Do **not** claim full GDPR compliance from tombstoning alone; distinguish pseudonymization, anonymization, minimization, revocation, account deletion, profile erasure, and retention (`OD-20`).
- Evaluate structured `RewardLedger.reason_code` **before** installing DB-level append-only triggers on `reward_ledger` (`OD-17`).
- Enforce strict `extra="forbid"` allowlist payload schemas on all People & Membership events; enforce one-human-per-membership lifetime invariant (`OD-18`) so unlinked/relinked profiles never silently re-attribute historical `Event.actor_id` rows to a different person.
- Separate simple self-service JSON export from a full formal DSAR/erasure process.

### D6 — Controlled Maintenance-Window Expand–Migrate–Contract (`OD-13`)
- Recommend **Option B (Expand–Migrate–Contract inside a brief controlled maintenance window without prolonged runtime dual-write)** over Option A (prolonged dual-write), matching PRP's self-hosted Docker Compose scale and bundled first-party SPA.
- Preserve `users.id` 1:1 as `space_memberships.id`; generate distinct UUIDs for `user_accounts.id` and `member_profiles.id`.
- Define rollback boundary at the **first unrepresentable state** (passive profiles, profile-based `RewardLedger`, revoked memberships, suspended accounts, erased PII, post-window writes).
- Never silently change semantic meaning of existing ID fields or populate `*_email` fields with display names.
- Require pre-flight cross-Space FK/identity audit (`PPL-010`) and row-by-row historical verification on a disposable PostgreSQL 16 dump copy.

### D7 — Five-Increment Delivery Roadmap & Separate Readiness Gates
Reorganize delivery into **Increment 0 (Platform Hardening — Track A)**, **Increment 1 (Identity Foundations)**, **Increment 2 (Household Participation)**, **Increment 3 (Membership & Guest Lifecycle)**, and **Increment 4 (Meal Participants — deferred/uncommitted, explicitly addressing integer `MealPlanEntry.servings` at `app/models/food.py:151,170`)**. Exclude medical/allergy guarantees, comprehensive profiling, pets, Economy, games, progression/unlocks, custom RBAC, and generalized actor frameworks. Track operational readiness gates (`OD-12`) separately from architecture approval.

---

## 3. Product Owner Decisions (Approved)

All 22 decisions (`OD-01`–`OD-22`) were formally approved by the Product Owner on 2026-12-06 in [09_OPEN_DECISIONS_AND_RISKS.md](../discovery/member-profile/09_OPEN_DECISIONS_AND_RISKS.md) and [11_PRODUCT_OWNER_REVIEW_PACK.md](../discovery/member-profile/11_PRODUCT_OWNER_REVIEW_PACK.md). Increment 1 implementation begins once GitHub Actions PostgreSQL 16 CI + live restore verification (`OD-12`) passes.
