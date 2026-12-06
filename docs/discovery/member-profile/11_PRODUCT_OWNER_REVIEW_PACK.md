# 11 — Product Owner Review Pack: People Foundations

**Status:** Approved & Verified (2026-12-06) — All Increment 1 Entry Gates Passed (CI run on commit `f9160a4`)
**Baseline:** `bfeac6f` + Track A Platform Hardening (see [10_PLATFORM_HARDENING_REPORT.md](10_PLATFORM_HARDENING_REPORT.md))
**ADR Reference:** [ADR-0004 (Accepted)](../../adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md)

---

## 1. Executive Summary

This review pack presents the revised **People Foundations** architecture, scope, migration options, and decision register for Personal Resource Planner (PRP). It incorporates all findings from the Product Owner's independent architecture review and pairs them with completed **Track A** platform hardening (backup/restore reliability, authorization ordering, Event PII closure, concurrency guards, SQLite FK enforcement, and PostgreSQL 16 + Playwright CI).

**Core recommendation:** Separate PRP's overloaded `User` table into three explicit, Space-safe entities:
1. **`UserAccount`** — Instance-level authentication identity (login credentials / IdP subject).
2. **`SpaceMembership`** — Space-level authorization binding (`UserAccount` + `Space` + `Role`: `OWNER`, `MEMBER`, `VIEWER`).
3. **`MemberProfile`** — Space-local household participant (may be linked to a `SpaceMembership`, or passive/unlinked such as a child or temporary guest, with zero login credentials).

**Key product guarantee:** Existing single-user and multi-user Spaces retain a calm, zero-friction experience—users are not forced through multi-member setup ceremonies unless they opt to add household members.

**What this pack asks of the Product Owner:** Review and record explicit decisions on **`OD-01` through `OD-22`** and formally approve (or request changes to) **`ADR-0004`** before any database migration (`011+`) or People API/UI code is written.

---

## 2. Revised Architecture Recommendation (D1–D7 Highlights)

| Area | Revised Design |
| --- | --- |
| **D1 — External Identity** | `UserAccount` uses `(identity_provider, external_subject_id)` with a composite partial unique index (`WHERE external_subject_id IS NOT NULL`), preventing cross-IdP subject collisions. |
| **D2 — Composite FK Integrity** | `MemberProfile` links to `SpaceMembership` via a nullable composite FK `(space_id, membership_id)` (`MATCH SIMPLE`) with `ON DELETE RESTRICT` (explicit unlink required before membership deletion) or `ON DELETE SET NULL (membership_id)` (PostgreSQL 15+ column-list form—evaluated in `OD-04` / `02_CONCEPTUAL_DOMAIN_MODEL.md`). |
| **D3 — Calm Single-User UX & Lifecycle Hook** | Single-member Spaces hide assignee/beneficiary clutter; cross-domain cleanup uses a synchronous, in-transaction `ProfileLifecycleHook` (no event bus or async framework). |
| **D4 — Conservative Delegation & Guest Expiry** | Reward redemption requires explicit authorization (`OD-08`); task rotation eligibility is explicit (`is_rotation_eligible`); system-generated events use explicit attribution (`OD-15`); guest profile expiration is enforced lazily on read/write (`OD-21`, no background cron required). |
| **D5 — Privacy & Event Boundaries** | Track A closed all direct `Event(...)` PII bypasses and separated `Event.actor_id` from `beneficiary_member_id`. Discovery distinguishes 7 privacy concepts, covers 6 PII surfaces, introduces `RewardLedger.reason_code` (`OD-17`), and adds a relinking guard for historical actor resolution (`OD-18`). |
| **D6 — Migration & Cutover** | Compares **Option A** (staged dual-write / zero-downtime) vs. **Option B** (controlled maintenance-window single cutover, `OD-13`), defines the exact *first-unrepresentable-state* rollback boundary, and enforces strict API field naming hygiene (`member_profile_id` vs. `user_account_id`). |
| **D7 — Increments & Product Fit** | Sequenced into **Increments 0–4** (Increment 0 = Track A + PO Gate; Increments 1–3 = People Foundations core; Increment 4 = deferred household food/meal-planning scaling, noting `MealPlanEntry.servings` integer constraint at `app/models/food.py:151,170`). |

---

## 3. Key Changes from Original Discovery Package

- **Track A already executed:** Security ordering, `Role` Space-scoping, direct `Event(...)` PII bypasses, actor-vs-beneficiary separation, concurrency locks, SQLite FK enforcement, backup/restore scripts, and CI pipelines were implemented and verified locally (`215` pytest passed, frontend build green, `7/7` Playwright smoke checks green).
- **Schema & FK rigor tightened:** Added `identity_provider` composite uniqueness (`D1`) and `MATCH SIMPLE` composite FK analysis (`D2`) to guarantee a `MemberProfile` can never link to a `SpaceMembership` in another Space.
- **Operational simplicity preserved:** Replaced background expiry jobs with lazy guest expiration (`OD-21`), kept lifecycle cleanup synchronous (`ProfileLifecycleHook`), and added Option B (controlled maintenance window) as a realistic migration alternative for self-hosted deployments (`OD-13`).
- **Backlog & decisions expanded:** Expanded decision register from `OD-01`–`OD-12` to **`OD-01`–`OD-22`** and backlog with 13 new traceable work items (`PPL-007` through `PPL-046`).

---

## 4. Consolidated Decision Register (`OD-01`–`OD-22`)

All 22 decisions were **approved by the Product Owner on 2026-12-06** (canonical IDs synchronized 1:1 with [09_OPEN_DECISIONS_AND_RISKS.md](09_OPEN_DECISIONS_AND_RISKS.md)).

| ID | Decision Topic | Approved Decision | Blocking Increment | Status |
| --- | --- | --- | --- | --- |
| `OD-01` | Creation authority for permanent passive profiles vs. temporary guests | Option B: `OWNER` creates permanent `RESIDENT` profiles; `OWNER` and `MEMBER` may create bounded temporary `GUEST` profiles (`expires_at` required) | Increment 2 | `Approved (Option B)` |
| `OD-02` | Delegated authority for task completion & reward redemption | Conservative (PO tightened): `OWNER` and `MEMBER` may complete tasks for passive profiles; **reward redemption** allowed for **`OWNER` on self & passive profiles only**, **`MEMBER` for self only**; delegated redemption of another linked member's points denied (`403`) | Increment 2 | `Approved (Conservative: OWNER only for self & passive profiles; MEMBER for self only)` |
| `OD-03` | Account linking & claiming mechanism for passive profiles | Option A: `OWNER`-administered linking (`POST /people/<id>/link`) first; defer self-service claim tokens | Increment 3 | `Approved (Option A)` |
| `OD-04` | Default `MemberProfile` outcome on `SpaceMembership` revocation | Option C: Explicit admin choice (`archive` vs. `keep_passive`), defaulting to `ARCHIVED` | Increment 3 | `Approved (Option C)` |
| `OD-05` | Distinguishing account deletion, access revocation & profile erasure | Option C: Explicit separation with user choice on self-requested account deletion (default: erase linked profile PII across Spaces; sole-`OWNER` transfer guarded) | Increment 2/3 | `Approved (Option C)` |
| `OD-06` | Free-text duplication in existing non-People immutable records | Option B: Stop duplicating high-risk personal free-text (`reason`, `notes`, `original_filename`) into new immutable `events`; keep strict allowlists on People events | Increment 1/2 | `Approved (Option B)` |
| `OD-07` | External subject identifiers in ownership & identity events | Option A: Emit internal pseudonymous UUIDs (`owner_membership_id`) only; never emit raw `subject_id` or `email` | Increment 1 | `Approved (Option A)` |
| `OD-08` | Email & subject visibility across Space roles | Option B: Restrict `email` strictly to self (`GET /api/auth/me`) and `OWNER` admin membership endpoints; hide `email`/`subject_id` from general directory, tasks, and rewards | Increment 1/2 | `Approved (Option B)` |
| `OD-09` | Explicit participation eligibility for task rotations (`ROUND_ROBIN`) | Option B: Explicit `eligible_for_rotation: bool` on `MemberProfile` (default `True` for non-`VIEWER` `RESIDENT`, `False` for `VIEWER` & `GUEST`) | Increment 1/2 | `Approved (Option B)` |
| `OD-10` | `RewardLedger` structural backfill strategy | Option A: Controlled one-time SQL backfill (`012`) verified row-by-row, followed by `NOT NULL` + DB-level append-only triggers (`013`) | Increment 1 | `Approved (Option A)` |
| `OD-11` | Automatic default `OWNER` `MemberProfile` creation | Option A: Auto-create linked `OWNER` profile during bootstrap and `POST /api/spaces` for zero-friction single-user UX | Increment 1 | `Approved (Option A)` |
| `OD-12` | Verified operational readiness gate before identity migration | Option A: Require green PostgreSQL 16 CI + live `backup_db.sh`/`verify_restore.sh` proof (satisfied via GitHub Actions `postgres-integration-tests` in the absence of a separate production server) | Increment 1 | `Approved (Option A — via GitHub Actions PG 16 CI)` |
| `OD-13` | Migration & maintenance-window strategy | **Option B:** Controlled maintenance-window Expand–Migrate–Contract cutover (no prolonged dual-write), dropping legacy `users` in `014` after soak | Increment 1 | `Approved (Option B)` |
| `OD-14` | Account provisioning & trusted identity provider contract | Option A: Fail-closed provisioning by default (accounts via bootstrap or `OWNER` invite; unrecognized subjects get `401`) | Increment 1 | `Approved (Option A)` |
| `OD-15` | System-generated `Event.actor_id` attribution | Option B for Increments 1–3 (lazy validation-time evaluation; zero synthetic users); Option A (`actor_type` + nullable `actor_id`) only if a true background worker is introduced | Increment 1/3 | `Approved (Option B for Inc 1–3)` |
| `OD-16` | Cross-module lifecycle integration contract | Option A: Synchronous in-process `ProfileLifecycleHook` protocol in the same SQLAlchemy transaction (no message bus) | Increment 2 | `Approved (Option A)` |
| `OD-17` | `RewardLedger` free-text & reason-code strategy | Option B: Add structured `reason_code` + optional short non-PII `reason_note` before installing DB-level append-only triggers | Increment 1/2 | `Approved (Option B)` |
| `OD-18` | Historical actor resolution & relinking policy | Option A: One-human-per-membership lifetime invariant; forbid relinking an unlinked `SpaceMembership` to a different `MemberProfile`; resolve departed actors as `"Former member"` | Increment 1/3 | `Approved (Option A)` |
| `OD-19` | Concurrency & idempotency requirements | Option A: Retain Track A DB locks/conditional `UPDATE`s + add multi-connection PostgreSQL concurrency tests | Increment 1/2 | `Approved (Option A)` |
| `OD-20` | Legacy personal data, retention & backup handling | Option A: Retain immutable legacy `events` with read-time redaction, document `14`-day backup expiry, separate simple JSON export from formal DSAR | Increment 3 | `Approved (Option A)` |
| `OD-21` | Guest participation vs. guest access expiration | Option A: Lazy validation-time expiration (`expires_at <= now()`) on read, assignment, and `authorize_space_access` — zero background cron | Increment 3 | `Approved (Option A)` |
| `OD-22` | Disabled-module mutation & maintenance semantics | Option A: Skip automated cross-module writes (`tasks` consumable deduction, `procurement` `auto_receive`) when target domain is disabled; mandatory profile lifecycle cleanup always runs | Increment 2 | `Approved (Option A)` |

---

## 5. Revised Scope & Delivery Increments

| Increment                                              | Scope                                                                                                                                                                   | Entry Gate                                                                                                                             |
| ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| **Increment 0 (Done locally / CI pending)**            | Track A Platform Hardening (A1–A5) + Discovery Revision + PO Review Gate                                                                                                | Complete                                                                                                                               |
| **Increment 1 — Core Identity & Schema Cutover**       | `UserAccount`, `SpaceMembership`, `MemberProfile` tables, Alembic migration (`011+`), backfill, historical verification, auth resolution                                | PO sign-off on `ADR-0004` + `OD-01`–`OD-06`, `OD-10`, `OD-13`, `OD-15`, `OD-18`, `OD-19` + green PostgreSQL 16 CI & live restore proof |
| **Increment 2 — Household Participation & Delegation** | Passive/guest profiles, People UI (calm single-user default), task assignment/rotation (`is_rotation_eligible`), conservative reward redemption, `ProfileLifecycleHook` | Increment 1 verified + PO sign-off on `OD-07`–`OD-09`, `OD-11`, `OD-14`, `OD-16`, `OD-17`, `OD-21`, `OD-22`                            |
| **Increment 3 — Lifecycle, Export & Cleanup**          | Account linking/unlinking, suspension/reactivation, simple export (`OD-20`), legacy `users` retirement (`OD-12`)                                                        | Increment 2 verified + PO sign-off on `OD-12`, `OD-20`                                                                                 |
| **Increment 4 — Deferred (Future)**                    | Extended `people` module (allergies, dietary preferences, meal-plan portion scaling — requires revisiting `MealPlanEntry.servings` integer constraint)                  | Separate future discovery & PO authorization                                                                                           |

---

## 6. Migration Alternatives (`OD-13`)

| Dimension | Option A: Staged Dual-Write Rollout | Option B: Controlled Maintenance-Window Cutover (Recommended for Self-Hosted) |
| --- | --- | --- |
| Downtime | Near-zero | Short planned maintenance window (minutes) |
| Complexity | High (dual-write triggers/services, drift reconciliation, two schema versions) | Low (single atomic migration transaction + row-by-row verification) |
| Rollback boundary | Complex once dual-write diverges | Clean pre-cutover `pg_restore` until first unrepresentable state (e.g., first passive profile or multi-Space account created) |
| Best fit | Multi-tenant SaaS with strict uptime SLA | Self-hosted household / single-instance Docker deployment |

---

## 7. Remaining Blockers & Production Readiness Gates

1. ~~**Product Owner decisions (`OD-01`–`OD-22`) & `ADR-0004` approval**~~ — **Completed (2026-12-06).**
2. ~~**GitHub Actions PostgreSQL 16 CI + live backup/restore verification (`OD-12`)**~~ — **Completed on commit `f9160a4` (2026-12-06).** All four GitHub Actions jobs (`backend-tests`, `postgres-integration-tests` including live `postgres:16-alpine` `backup_db.sh --once` + `verify_restore.sh`, `frontend-build`, and `browser-smoke-tests`) passed. *(Because there is no separate production server, this CI run satisfies both PostgreSQL 16 verification and the live restore proof; pre-flight production `users` audit is N/A until a live deployment exists.)*

---

## 8. Product Owner Approval Checklist

- [x] Reviewed [10_PLATFORM_HARDENING_REPORT.md](10_PLATFORM_HARDENING_REPORT.md) and accepted externally visible Track A behavior changes.
- [x] Reviewed [12_IMPLEMENTATION_READINESS.md](12_IMPLEMENTATION_READINESS.md) readiness statuses.
- [x] Recorded explicit decisions for `OD-01` through `OD-22` (at minimum Increment 1 blockers: `OD-01`–`OD-06`, `OD-10`, `OD-13`, `OD-15`, `OD-18`, `OD-19`).
- [x] Formally approved `ADR-0004` (changing status from `Proposed` to `Accepted` in a subsequent commit).
- [x] Confirmed PostgreSQL 16 CI and live restore verification are green before authorizing Increment 1 implementation.
