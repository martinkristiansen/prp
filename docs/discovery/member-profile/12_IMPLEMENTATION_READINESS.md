# 12 — Implementation Readiness Assessment

**Assessment Date:** December 2026 *(Updated after Product Owner Approval of ADR-0004 and OD-01–OD-22)*
**Baseline:** `bfeac6f` + Track A Platform Hardening (A1–A5) + Track B Discovery Revision (PO-Approved)
**Target Gate:** Authorization to begin **People Foundations — Increment 1**

> **Status Legend (Qualitative Only):**
> - `READY` — Verified and complete; no blocking gaps remain for this area.
> - `PARTIALLY READY` — Core foundations or local verification are complete, but specific technical or operational prerequisites remain before Increment 1 cutover.
> - `BLOCKED` — Cannot proceed until an explicit upstream dependency or gate is resolved.
> - `NOT VERIFIED` — Implementation exists, but required execution against the target runtime (PostgreSQL 16 / CI) has not yet been performed.

---

## Summary Matrix

| # | Readiness Area | Status | Primary Gate / Remaining Requirement |
| --- | --- | --- | --- |
| 1 | Architecture approval | `READY` | Product Owner approved `ADR-0004` (`Accepted`) and `OD-01`–`OD-22` (2026-12-06) |
| 2 | Security | `PARTIALLY READY` | Track A fixes verified locally and `OD-02`/`OD-08`/`OD-14` approved; pending PostgreSQL 16 CI verification |
| 3 | Privacy | `PARTIALLY READY` | Track A closed Event PII bypasses and `OD-05`–`OD-07`/`OD-17`/`OD-18`/`OD-20` approved; Increment 1–2 schema/runtime changes pending |
| 4 | Data integrity | `PARTIALLY READY` | SQLite FKs & concurrency guards verified locally; live PostgreSQL 16 CI verification & `reward_ledger` DB immutability trigger pending |
| 5 | Operational recovery | `NOT VERIFIED` | Backup/restore scripts & healthcheck implemented and stub-tested; pending GitHub Actions PostgreSQL 16 live `backup_db.sh` + `verify_restore.sh` run |
| 6 | Migration | `PARTIALLY READY` | `OD-10`, `OD-12`, `OD-13` (Option B), `OD-14` approved; no separate production DB to audit; pending PG 16 CI gate before authoring `011+` |
| 7 | Automated testing | `PARTIALLY READY` | `215` SQLite+FK pytest, frontend build, and `7/7` local Playwright smoke tests green; pending GitHub Actions `postgres-integration-tests` & `browser-smoke-tests` run |
| 8 | Product scope | `READY` | Product Owner approved Increments 1–3, deferred Increment 4, and `OD-01`–`OD-22` (including tightened `OD-02` reward redemption rule) |
| 9 | Implementation dependencies | `BLOCKED` | Sole remaining gate: green GitHub Actions `postgres-integration-tests` (incl. live PG 16 restore) and `browser-smoke-tests` run (`OD-12`) |

---

## Detailed Area-by-Area Evaluation

### 1. Architecture Approval — `READY`
- **Supporting Evidence:**
  - `ADR-0004` (`docs/adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md`) is formally `Accepted` (2026-12-06).
  - All 22 open decisions (`OD-01`–`OD-22`) are recorded as `Approved` in `09_OPEN_DECISIONS_AND_RISKS.md` and `11_PRODUCT_OWNER_REVIEW_PACK.md`.
- **Remaining Requirements:**
  - None.

### 2. Security — `PARTIALLY READY`
- **Supporting Evidence:**
  - Track A (`A2`) enforced strict `401 -> 404 -> 403 capability -> 403 MODULE_DISABLED` ordering in `app/core/authorization.py`, scoped `Role` queries to `space_id`, validated cross-Space `assigned_to` on task trigger (`400`), excluded `VIEWER` from `ROUND_ROBIN`, and hardened frontend fail-closed defaults (`App.tsx`, `AppHeader.tsx`).
  - Product Owner approved `OD-02` (tightened: `OWNER` redeems for self & passive profiles only; `MEMBER` for self only; no redemption for another linked member), `OD-08` (email/subject minimization), and `OD-14` (fail-closed provisioning).
- **Remaining Requirements:**
  - Confirm Track A security suite passes on PostgreSQL 16 in GitHub Actions CI, and verify `SpaceMembership` authorization invariants during Increment 1.

### 3. Privacy — `PARTIALLY READY`
- **Supporting Evidence:**
  - Track A (`A3`) closed all 3 direct `Event(...)` bypasses (`app/database.py`, `scripts/migrate_user_identities.py`), removed `owner_subject_id` from `SPACE_OWNERSHIP_INITIALIZED`, added strict `extra="forbid"` allowlist schemas in `app/schemas/events.py`, expanded `PII_KEY_PATTERNS`, separated `Event.actor_id` from `beneficiary_member_id`, and hardened the static AST audit across both `app/` and `scripts/`.
  - Product Owner approved `OD-05`, `OD-06`, `OD-07`, `OD-17`, `OD-18`, and `OD-20`.
- **Remaining Requirements:**
  - Implement `RewardLedger.reason_code` (`OD-17`) before DB-level append-only triggers (`PPL-060`) and enforce one-human-per-membership lifetime (`OD-18`) during Increments 1–3.

### 4. Data Integrity — `PARTIALLY READY`
- **Supporting Evidence:**
  - Track A (`A4`, `A5`) enabled `PRAGMA foreign_keys=ON` in `tests/conftest.py` (exposing and fixing 10 `Space`/`Role` flush-ordering bugs), added atomic conditional `UPDATE` guards in `complete_task_instance` and `skip_task_instance`, added PostgreSQL `with_for_update()` row locks in `redeem_rewards`, `claim_quest`, `bootstrap_production_database`, and `transfer_space_ownership`, and tightened cross-module boundaries.
- **Remaining Requirements:**
  - Execute the full test suite and Alembic migrations against live PostgreSQL 16 in GitHub Actions CI.
  - Add PostgreSQL `BEFORE UPDATE OR DELETE` immutability trigger for `reward_ledger` (matching `events`) in Increment 1 (`PPL-060`).

### 5. Operational Recovery — `NOT VERIFIED`
- **Supporting Evidence:**
  - Track A (`A1`) rewrote `scripts/backup_db.sh` (`pg_dump -Fc`, `pg_restore --list` validation, paired media tar + `tar -tzf`, atomic publish, no pruning on failure, status files), added `scripts/verify_restore.sh` (with fail-closed DB-name guard), added `prp-backup` media mount and Docker `healthcheck` in `docker-compose.prod.yml`, updated `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md`, and passed 5/5 stubbed tests in `tests/test_backup_reliability.py`.
- **Remaining Requirements:**
  - Confirm green execution of `scripts/backup_db.sh --once` and `scripts/verify_restore.sh` inside GitHub Actions `postgres-integration-tests` against live PostgreSQL 16 (satisfies `OD-12` in the absence of a separate production server).

### 6. Migration — `PARTIALLY READY`
- **Supporting Evidence:**
  - `06_MIGRATION_STRATEGY.md` documents Option B (controlled maintenance-window Expand–Migrate–Contract cutover, approved in `OD-13`), defines the *first-unrepresentable-state* rollback boundary, specifies row-by-row historical verification, and establishes strict API field naming hygiene.
  - Product Owner approved `OD-10`, `OD-12`, `OD-13`, and `OD-14`; no separate live production database exists to audit.
- **Remaining Requirements:**
  - Pass the GitHub Actions PostgreSQL 16 CI gate (`OD-12`) before authoring Alembic `011`–`013`.

### 7. Automated Testing — `PARTIALLY READY`
- **Supporting Evidence:**
  - Local verification passed: `215 passed` in `pytest -q` (SQLite + `PRAGMA foreign_keys=ON`), `tsc && vite build` (`exit 0`), and `scripts/e2e_smoke_suite.py` (`7/7` portable Playwright smoke checks passed including `390x844` mobile viewport).
  - `.github/workflows/ci.yml` defines `postgres-integration-tests` and `browser-smoke-tests`.
- **Remaining Requirements:**
  - Confirm all four GitHub Actions jobs (`backend-tests`, `postgres-integration-tests`, `frontend-build`, `browser-smoke-tests`) pass on `main`.

### 8. Product Scope — `READY`
- **Supporting Evidence:**
  - Product Owner formally approved Increments 1–3, deferred Increment 4, and all `OD-01`–`OD-22` decisions (including tightened `OD-02`).
- **Remaining Requirements:**
  - None.

### 9. Implementation Dependencies — `BLOCKED`
- **Supporting Evidence:**
  - Product Owner approval of `ADR-0004` and `OD-01`–`OD-22` is complete; all local Track A prerequisites are verified.
- **Remaining Requirements:**
  - Sole remaining gate before starting Increment 1: green GitHub Actions run confirming `postgres-integration-tests` (including live PostgreSQL 16 `backup_db.sh --once` + `verify_restore.sh`) and `browser-smoke-tests` pass (`OD-12`).
