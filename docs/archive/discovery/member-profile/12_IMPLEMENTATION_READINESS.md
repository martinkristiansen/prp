# 12 — Implementation Readiness Assessment

**Assessment Date:** December 2026 *(Updated after Increment 3 Green PG 16 CI `1ab0c15` + `PPL-061` Contract Cleanup Local Verification)*
**Baseline:** `PPL-061` (`015_drop_legacy_users`; Increments 0–3 verified green on PG 16 CI through `1ab0c15`; `PPL-061` PG 16 CI pending push)
**Target Gate:** People Foundations **Increments 1–3 + `PPL-061` Contract Cleanup Complete** (Increment 4 deferred)

> **Status Legend (Qualitative Only):**
> - `READY` — Verified and complete; no blocking gaps remain for this area.
> - `PARTIALLY READY` — Core foundations or verification are complete, with bounded follow-up items scheduled inside Increment 1.
> - `BLOCKED` — Cannot proceed until an explicit upstream dependency or gate is resolved.
> - `NOT VERIFIED` — Implementation exists, but required execution against the target runtime has not yet been performed.

---

## Summary Matrix

| # | Readiness Area | Status | Primary Evidence / Remaining Item |
| --- | --- | --- | --- |
| 1 | Architecture approval | `READY` | Product Owner approved `ADR-0004` (`Accepted`) and `OD-01`–`OD-22` (2026-12-06) |
| 2 | Security | `READY` | Track A security hardening verified on both SQLite+FK and PostgreSQL 16 CI (`f9160a4`); `OD-02`, `OD-08`, `OD-14` approved |
| 3 | Privacy | `READY` | Track A Event PII closure verified on SQLite+FK and PostgreSQL 16 CI (`f9160a4`); `OD-05`–`OD-07`, `OD-17`, `OD-18`, `OD-20` approved for Increment 1–3 implementation |
| 4 | Data integrity | `READY` | Increments 0–3 verified green on PG 16 CI & live restore (`1ab0c15`, including `events` + `reward_ledger` DB append-only triggers and multi-threaded last-`OWNER` concurrency); `PPL-061` (`015_drop_legacy_users`) drops legacy `users` table & columns and enforces composite `fk_events_space_actor` (verified locally; PG 16 CI pending push) |
| 5 | Operational recovery | `READY` | Live `postgres:16-alpine` `backup_db.sh --once` + `verify_restore.sh` verified green in GitHub Actions (`f9160a4`) |
| 6 | Migration | `READY` | `OD-10`, `OD-12`, `OD-13` (Option B), `OD-14` approved; PostgreSQL 16 `alembic upgrade head` & `alembic check` verified green (`f9160a4`) |
| 7 | Automated testing | `READY` | All 4 GitHub Actions jobs green on `f9160a4` (SQLite+FK, PostgreSQL 16 integration/migration/restore, frontend build, Playwright smoke) |
| 8 | Product scope | `READY` | Product Owner approved Increments 1–3, deferred Increment 4, and `OD-01`–`OD-22` (including tightened `OD-02`) |
| 9 | Implementation dependencies | `READY` | All Increment 1 entry gates passed; authorized to begin Increment 1 |

---

## Detailed Area-by-Area Evaluation

### 1. Architecture Approval — `READY`
- **Supporting Evidence:** `ADR-0004` is formally `Accepted` (2026-12-06) and all 22 decisions (`OD-01`–`OD-22`) are `Approved` in `09_OPEN_DECISIONS_AND_RISKS.md` and `11_PRODUCT_OWNER_REVIEW_PACK.md`.
- **Remaining Requirements:** None.

### 2. Security — `READY`
- **Supporting Evidence:** Track A (`A2`) authorization ordering, Space-scoped `Role` enforcement, cross-Space `assigned_to` validation, `ROUND_ROBIN` `VIEWER` exclusion, and frontend fail-closed defaults passed on both SQLite+FK and PostgreSQL 16 CI (`f9160a4`). `OD-02`, `OD-08`, and `OD-14` are approved.
- **Remaining Requirements:** Enforce `SpaceMembership` and approved `OD-02`/`OD-08`/`OD-14` rules during Increment 1–2 implementation.

### 3. Privacy — `READY`
- **Supporting Evidence:** Track A (`A3`) closed all direct `Event(...)` PII bypasses, separated `Event.actor_id` from `beneficiary_member_id`, and hardened the static AST audit across `app/` and `scripts/`—verified green on SQLite+FK and PostgreSQL 16 CI (`f9160a4`). `OD-05`–`OD-07`, `OD-17`, `OD-18`, and `OD-20` are approved.
- **Remaining Requirements:** Implement `RewardLedger.reason_code` (`OD-17`) before DB-level append-only triggers (`PPL-060`) and enforce one-human-per-membership lifetime (`OD-18`) during Increments 1–3.

### 4. Data Integrity — `READY`
- **Supporting Evidence:** Increments 0–3 passed all 4 GitHub Actions jobs (`1ab0c15`), including PostgreSQL 16 migrations, multi-threaded concurrency tests (task completion, reward redemption, simultaneous last-`OWNER` revocation), and live `postgres:16-alpine` restore verification asserting both `prevent_event_update_delete` and `prevent_reward_ledger_update_delete`. `PPL-061` (`015_drop_legacy_users`) additionally repointed all 7 actor/creator FKs to `space_memberships.id` (composite Space-scoped FK on `events`), made `reward_ledger.member_profile_id` `NOT NULL`, and dropped the deprecated legacy columns and `users` table (verified locally with zero model drift).
- **Remaining Requirements:** Confirm green GitHub Actions PostgreSQL 16 CI + restore verification run after pushing `PPL-061`.

### 5. Operational Recovery — `READY`
- **Supporting Evidence:** Live `postgres:16-alpine` execution of `scripts/backup_db.sh --once` and `scripts/verify_restore.sh` (custom-format dump TOC check, paired media archive check, disposable restore, core table counts, and `prevent_event_update_delete` trigger verification) passed in GitHub Actions (`f9160a4`).
- **Remaining Requirements:** None for Increment 1 entry (`OD-12` satisfied).

### 6. Migration — `READY`
- **Supporting Evidence:** Option B (controlled maintenance-window Expand–Migrate–Contract, `OD-13`), `OD-10`, `OD-12`, and `OD-14` are approved; PostgreSQL 16 `alembic upgrade head`, `alembic check` (zero model drift), and idempotent `bootstrap_prod.py` passed on `f9160a4`.
- **Remaining Requirements:** None for Increment 1 entry; author and verify Alembic `011`–`013` on both SQLite and PostgreSQL 16 as part of Increment 1.

### 7. Automated Testing — `READY`
- **Supporting Evidence:** All four GitHub Actions jobs (`backend-tests`, `postgres-integration-tests`, `frontend-build`, `browser-smoke-tests`) passed on commit `f9160a4`.
- **Remaining Requirements:** None for Increment 1 entry.

### 8. Product Scope — `READY`
- **Supporting Evidence:** Product Owner approved Increments 1–3, deferred Increment 4, and all `OD-01`–`OD-22` decisions (including tightened `OD-02`).
- **Remaining Requirements:** None.

### 9. Implementation Dependencies — `READY`
- **Supporting Evidence:** Both Product Owner approval (`ADR-0004`, `OD-01`–`OD-22`) and the `OD-12` PostgreSQL 16 CI + live restore gate (`f9160a4`) are complete.
- **Remaining Requirements:** None — ready to begin **People Foundations — Increment 1**.
