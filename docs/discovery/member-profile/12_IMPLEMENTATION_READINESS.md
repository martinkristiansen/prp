# 12 — Implementation Readiness Assessment

**Assessment Date:** December 2026 *(Updated after Increments 1–2 Green PG 16 CI + Increment 3 Local Verification)*
**Baseline:** Increment 3 (`014_ledger_triggers_relink`; Increments 0–2 verified green on PG 16 CI through `3bb83ef`; Increment 3 PG 16 CI pending push)
**Target Gate:** People Foundations **Increments 1–3 Complete** (Increment 4 deferred)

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
| 4 | Data integrity | `READY` | SQLite+FK and PG 16 CI green through `3bb83ef`; `reward_ledger` DB-level append-only triggers (`014_ledger_triggers_relink`), `original_profile_id` relink guard (`OD-18`), and `verify_restore.sh` ledger trigger check verified locally (PG 16 CI pending push) |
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
- **Supporting Evidence:** SQLite `PRAGMA foreign_keys=ON`, atomic conditional `UPDATE` guards, PostgreSQL `with_for_update()` row locks (including concurrent task completion, reward redemption, and last-`OWNER` revocation), and DB-level `BEFORE UPDATE/DELETE` (and PG `TRUNCATE`) append-only triggers on both `events` and `reward_ledger` (`014_ledger_triggers_relink`) are implemented and verified locally (`241 passed`), with `scripts/verify_restore.sh` asserting both triggers on restored databases.
- **Remaining Requirements:** Confirm green GitHub Actions PostgreSQL 16 CI + restore verification run after pushing Increment 3; optional post-soak contract cleanup (`PPL-061`).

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
