# 10 — Platform Hardening Report (Track A)

**Status:** Completed (Local Verification Passed; Live PostgreSQL 16 & GitHub Actions CI Pending Execution)
**Baseline Commit:** `bfeac6f` (`main`, Alembic revision `010_space_modules`)
**Scope:** Bounded, independently justified hardening improvements to the existing Personal Resource Planner (PRP) platform (Work Packages A1–A5). Zero People Foundations schema, migration (`011`), API, or UI changes were introduced.

---

## 1. Baseline & Execution Environment

| Property | Observed Value |
| --- | --- |
| Git baseline | `bfeac6fb506b94969912dca5129b030845e583c0` (`main`) |
| Alembic revision | `010_space_modules` (unchanged) |
| Host OS | Windows 11 (PowerShell 5.1) |
| Python | `3.12.10` (`.venv`) |
| Node / npm | `v24.20.0` / `11.19.0` |
| POSIX shell (for backup script tests) | Git `sh.exe` / `bash.exe` |
| Docker / PostgreSQL 16 locally | **Unavailable** (`docker` not installed; `psql` not installed; `localhost:5432` refused) |

---

## 2. Verified Findings (Discrepancies & Platform Weaknesses)

Inspection of the `bfeac6f` baseline confirmed the following concrete defects in the existing platform:

1. **Backup pipeline failure modes (`scripts/backup_db.sh`, `docker-compose.prod.yml`):**
   - Pipe-based `pg_dump | gzip` under `sh` (without `pipefail`) masked upstream `pg_dump` failures behind `gzip`'s exit code.
   - No archive integrity validation (`pg_restore --list`) existed before publishing or pruning old backups; failed runs could prune older valid backups.
   - Uploaded media (`/data/uploads`, volume `prp_uploads_data`) was not mounted in `prp-backup` and not backed up alongside the database.
   - `prp-backup` had no Docker `healthcheck` or staleness signal, and `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md` had no disposable restore verification procedure.
2. **Authorization & tenant-scoping ordering (`app/core/authorization.py`, `app/api/*.py`):**
   - `authorize_space_access` checked Space existence before authentication, allowing unauthenticated probes to distinguish valid vs. invalid Space UUIDs (`401` vs. `404`).
   - Blueprint-level `register_blueprint_module_guard` ran before route-level capability checks, leaking `MODULE_DISABLED` (`403`) to callers who lacked write capability (e.g., `VIEWER`s attempting mutations on a disabled module).
   - `user.role` relied on an unscoped relationship rather than explicitly scoping `Role.space_id == space_id` (`app/core/authorization.py`, `app/api/spaces.py`).
   - `create_task_instance` (`POST /tasks/definitions/<id>/trigger`) did not validate explicit `assigned_to` against the target `space_id`, and `ROUND_ROBIN` auto-assignment (`app/services/tasks/common.py`) could select `VIEWER` users.
   - Frontend `App.tsx` defaulted `canWrite` and `canImportHA` permissively while `currentUser === null`, and `AppHeader.tsx` displayed a hardcoded `'dev@prp.local'` fallback while loading.
3. **Audit attribution & Event PII bypasses (`app/services/tasks/executions.py`, `app/database.py`, `scripts/migrate_user_identities.py`, `app/api/spaces.py`):**
   - `complete_task_instance` conflated the authenticated caller (`Event.actor_id`) with the credited beneficiary (`member_id`), writing `member_id` as `Event.actor_id` when a caller completed a task on another member's behalf.
   - Three code paths (`app/database.py::bootstrap_production_database`, `app/database.py::transfer_space_ownership`, `scripts/migrate_user_identities.py`) instantiated `Event(...)` directly, bypassing `emit_event` sanitization and emitting raw emails/subjects (`owner_email`, `owner_subject_id`, `new_owner_email`, etc.).
   - `app/api/spaces.py::create_empty_space` included `owner_subject_id` in `SPACE_OWNERSHIP_INITIALIZED` payload, and `PII_KEY_PATTERNS` did not cover `subject_id` / `*_subject` keys.
   - The static AST audit in `tests/test_phase3_infra_and_pii.py` only scanned `app/` (missing `scripts/`), did not forbid direct `Event(...)` calls, and did not recurse into nested dictionary literals.
4. **Concurrency & cross-module boundary gaps (`app/services/tasks/executions.py`, `app/services/quest_service.py`, `app/database.py`, `app/services/procurement_service.py`, `app/api/items.py`, `app/api/containers.py`, `app/api/integrations.py`):**
   - `complete_task_instance` and `skip_task_instance` used check-then-act status transitions without an atomic conditional `UPDATE`, allowing concurrent duplicate completions / reward credits.
   - `redeem_rewards`, `claim_quest`, `bootstrap_production_database`, and `transfer_space_ownership` lacked PostgreSQL `SELECT ... FOR UPDATE` row locks.
   - `maybe_create_restock_suggestion` still created procurement suggestions when the `procurement` module was disabled; `POST /items` and `POST /items/batch` did not resolve `ItemTemplate.domain` before checking module enablement; `GET /containers/<id>` returned `FOOD` items even when `food` was disabled; Home Assistant import did not require `inventory` to be enabled.
5. **Test infrastructure blind spots (`tests/conftest.py`, `.github/workflows/ci.yml`, `scripts/e2e_browser_test.py`):**
   - SQLite test connections ran without `PRAGMA foreign_keys=ON`. Enabling it immediately exposed **10 existing test fixtures** across 6 test files that inserted `Role` before flushing `Space` (`db_session.add_all([space, role, user])`), which would also fail on PostgreSQL.
   - CI ran pytest only against SQLite, with no PostgreSQL 16 integration / migration / restore job and no portable Playwright browser smoke job.
   - Existing E2E scripts contained hardcoded Windows paths.

---

## 3. Implemented Corrections (Work Packages A1–A5)

### A1 — Backup & Recovery Reliability (`PPL-001`, `PPL-002`)
- Rewrote `scripts/backup_db.sh` (POSIX `/bin/sh`): supports `--once` / `BACKUP_RUN_ONCE=1`, single-process `pg_dump -Fc -Z 9 --no-owner --no-acl -f`, mandatory `pg_restore --list` TOC validation, paired `BACKUP_MEDIA_DIR` tar archive + `tar -tzf` integrity check, atomic publish (`mv`), `.last_success_epoch` + `.last_status.json` status artifacts, and **zero pruning on failure**.
- Created `scripts/verify_restore.sh`: disposable PostgreSQL restore verification script with fail-closed database-name guard (refuses unless `VERIFY_PG_DB` contains `test`, `verify`, or `restore`), validating core tables (`spaces`, `users`, `events`, `items`, `reward_ledger`, `space_modules`) and the `prevent_event_update_delete` immutability trigger.
- Updated `docker-compose.prod.yml`: mounts `prp_uploads_data:/data/uploads:ro` in `prp-backup`, adds `BACKUP_MEDIA_DIR` and `BACKUP_MAX_AGE_SECONDS`, and configures a container `healthcheck` verifying `.last_success_epoch` freshness.
- Updated `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md` Section 3 for `.dump` (`pg_restore`) + paired `prp_uploads_<ts>.tar.gz`, legacy `.sql.gz` fallback, `verify_restore.sh`, and DB/media consistency-window guidance.
- Added `tests/test_backup_reliability.py` (5 unit/integration tests executing `backup_db.sh --once` with stubbed `pg_dump`/`pg_restore`).

### A2 — Security & Authorization Hardening (`PPL-006`, `PPL-007`)
- Enforced strict 4-step authorization order in `app/core/authorization.py`:
  1. Authenticate caller (`401`)
  2. Verify Space existence & membership (`404`)
  3. Resolve Space-scoped `Role` (`Role.space_id == space_id`) & required capability (`403`)
  4. Verify required module is enabled (`403 MODULE_DISABLED`)
- Scoped `Role` joins in `app/api/spaces.py` (`list_user_spaces` and `create_empty_space`).
- Replaced blueprint-level `register_blueprint_module_guard` with per-route `authorize_space_access(..., required_capability=..., required_module=...)` across `food.py`, `recipes.py`, `procurement.py`, `quests.py`, and `integrations.py`.
- Validated explicit `assigned_to` in `create_task_instance` (`400` on cross-Space user) and restricted `ROUND_ROBIN` assignee resolution to Space-scoped `OWNER`/`MEMBER` roles (excluding `VIEWER`).
- Hardened frontend fail-closed defaults in `frontend/src/App.tsx` (`canWrite` / `canImportHA` default `false` while `currentUser === null`) and replaced hardcoded `'dev@prp.local'` in `frontend/src/app/AppHeader.tsx` with a neutral loading indicator.

### A3 — Audit Attribution & Privacy Boundary Hardening (`PPL-005`, `PPL-008`)
- Separated authenticated actor from task beneficiary in `app/services/tasks/executions.py::complete_task_instance` and `app/api/tasks/executions.py`: `Event.actor_id` always records the authenticated caller (`user.id`), `TASK_INSTANCE_COMPLETED` records `beneficiary_member_id`, while `RewardLedger.member_id` and `TaskInstance.assigned_to` credit the beneficiary.
- Added strict `ConfigDict(extra="forbid")` allowlist payload schemas in `app/schemas/events.py` (`SpaceOwnershipInitializedPayload`, `SpaceOwnershipTransferredPayload`, `UserSubjectMigratedPayload`).
- Added `subject_id`, `owner_subject`, `actor_subject`, `user_subject` to `PII_KEY_PATTERNS` in `app/services/event_service.py`.
- Closed all three direct `Event(...)` bypasses (`app/database.py` x2, `scripts/migrate_user_identities.py`) by routing through `emit_event` + allowlisted schemas, and removed `owner_subject_id` from `app/api/spaces.py::create_empty_space`.
- Hardened the static AST audit in `tests/test_phase3_infra_and_pii.py` to scan both `app/` and `scripts/`, forbid direct `Event(...)` outside `event_service.py`, detect aliased/attribute `emit_event` calls, and inspect nested `ast.Dict` literals.

### A4 — Concurrency & Bounded Module Boundary Hardening (`PPL-009`, bounded `PPL-033`/`PPL-044`)
- Replaced check-then-act transitions in `complete_task_instance` and `skip_task_instance` with atomic conditional `UPDATE task_instances ... WHERE status NOT IN ('DONE', 'SKIPPED')` verifying `rowcount == 1`.
- Added PostgreSQL `with_for_update()` row locks in `redeem_rewards` (`User`), `claim_quest` (`Space`), and `bootstrap_production_database` / `transfer_space_ownership` (`Space`).
- Guarded `maybe_create_restock_suggestion` when `procurement` is disabled; resolved `ItemTemplate.domain` before checking module enablement on `POST /items` and `POST /items/batch`; filtered `GET /containers/<id>` items by enabled item domains; required `inventory` in addition to `integrations` on HA preview/import.
- Added `tests/test_security_hardening_track_a.py` (12 new tests covering A2, A3, A4, and SQLite FK enforcement).

### A5 — Test Infrastructure & CI Verification (`PPL-003`, `PPL-004`)
- Enabled `PRAGMA foreign_keys=ON` on SQLite test connections in `tests/conftest.py` (toggling `OFF -> ON` strictly around teardown table truncation) and fixed all 10 exposed `Space` -> `Role` flush-ordering bugs across 6 test files.
- Updated `.github/workflows/ci.yml` with `postgres-integration-tests` (PostgreSQL 16 service container running `alembic upgrade head`, `alembic check`, `bootstrap_prod.py`, `backup_db.sh --once` + `verify_restore.sh`, and `pytest -v` against `TEST_DATABASE_URL`) and `browser-smoke-tests` (Playwright Chromium running `scripts/e2e_smoke_suite.py`).
- Created portable `scripts/e2e_smoke_suite.py` (disposable migrated SQLite DB + local SPA server on ephemeral port, zero hardcoded paths, 7 core UI/API flows including `390x844` mobile viewport) and removed hardcoded Windows paths from `scripts/e2e_browser_test.py` and `scripts/test_drag_and_drop.py`.

---

## 4. Exact List of Modified & Created Track A Files

### Modified Files (35)
- `.github/workflows/ci.yml`
- `app/api/containers.py`
- `app/api/food.py`
- `app/api/integrations.py`
- `app/api/items.py`
- `app/api/procurement.py`
- `app/api/quests.py`
- `app/api/recipes.py`
- `app/api/spaces.py`
- `app/api/tasks/definitions.py`
- `app/api/tasks/executions.py`
- `app/core/authorization.py`
- `app/database.py`
- `app/schemas/events.py`
- `app/services/event_service.py`
- `app/services/procurement_service.py`
- `app/services/quest_service.py`
- `app/services/tasks/common.py`
- `app/services/tasks/executions.py`
- `docker-compose.prod.yml`
- `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md`
- `frontend/src/App.tsx`
- `frontend/src/app/AppHeader.tsx`
- `scripts/backup_db.sh`
- `scripts/e2e_browser_test.py`
- `scripts/migrate_user_identities.py`
- `scripts/test_drag_and_drop.py`
- `tests/conftest.py`
- `tests/test_context_bridge.py`
- `tests/test_epic_a.py`
- `tests/test_epic_ux2_mobile_media_quests.py`
- `tests/test_hardening_security.py`
- `tests/test_module_registry.py`
- `tests/test_phase3_infra_and_pii.py`
- `tests/test_spaces_and_onboarding.py`

### Created Files (4)
- `scripts/e2e_smoke_suite.py`
- `scripts/verify_restore.sh`
- `tests/test_backup_reliability.py`
- `tests/test_security_hardening_track_a.py`

*(Track B documentation files are tracked separately in `docs/discovery/member-profile/` and `docs/adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md`. `prp_dev.db`, `screenshots/*.png`, and `docs/.obsidian/` were untouched.)*

---

## 5. Executed vs. Unexecuted Verification

### Executed Locally (All Passed)
| Verification | Command | Result |
| --- | --- | --- |
| Full backend test suite (SQLite + `PRAGMA foreign_keys=ON`) | `.\.venv\Scripts\pytest.exe -q` | **`215 passed` in 43.12s** (baseline was `198`; +5 backup reliability, +12 Track A security/concurrency/FK tests) |
| Backup script reliability tests (via Git `sh.exe` + stubbed `pg_dump`/`pg_restore`) | `.\.venv\Scripts\pytest.exe tests/test_backup_reliability.py -v` | **`5 passed`** |
| Frontend TypeScript typecheck & production build | `Set-Location frontend; npm run build` (`tsc && vite build`) | **`exit 0` (7.75s)** |
| Portable Playwright browser smoke suite (7 flows incl. `390x844` mobile) | `.\.venv\Scripts\python.exe scripts/e2e_smoke_suite.py` | **`exit 0` (`ALL 7 PORTABLE PLAYWRIGHT SMOKE CHECKS PASSED`)** |

### NOT Executed Locally (Must Be Run in CI / Staging Before Production Cutover)
| Verification | Reason Not Executed Locally | Where Configured |
| --- | --- | --- |
| PostgreSQL 16 integration & migration test suite (`alembic upgrade head`, `alembic check`, `bootstrap_prod.py`, `pytest -v` on PG 16) | Docker and PostgreSQL 16 are not installed on the local Windows workstation | `.github/workflows/ci.yml` (`postgres-integration-tests`) |
| Live PostgreSQL 16 `backup_db.sh --once` + `verify_restore.sh` restore proof | Requires real `pg_dump` / `pg_restore` against PostgreSQL 16 | `.github/workflows/ci.yml` (`postgres-integration-tests`) & `scripts/verify_restore.sh` |
| GitHub Actions `browser-smoke-tests` job (Linux Playwright Chromium) | Local workspace was not pushed to GitHub per scope guardrails | `.github/workflows/ci.yml` (`browser-smoke-tests`) |

---

## 6. Externally Visible Behavior & Compatibility Changes

All Track A behavior changes are intentional security, privacy, or boundary fixes:

1. **Unauthenticated requests to unknown Space UUIDs:** Now return `401` instead of `404` (closes Space UUID enumeration).
2. **`VIEWER` mutation on a disabled module:** Now returns `403` capability error instead of `403 MODULE_DISABLED` (capability precedes module enablement).
3. **`ROUND_ROBIN` task assignment:** Excludes `VIEWER` users; only Space-scoped `OWNER` and `MEMBER` users are eligible.
4. **Explicit cross-Space `assigned_to` on task trigger (`POST /tasks/definitions/<id>/trigger`):** Now returns `400` instead of persisting an invalid cross-Space assignee.
5. **Ownership & identity migration event payloads (`SPACE_OWNERSHIP_INITIALIZED`, `SPACE_OWNERSHIP_TRANSFERRED`, `USER_SUBJECT_MIGRATED`):** No longer emit cleartext `owner_email`, `owner_subject_id`, `new_owner_email`, or raw subject strings; they emit internal IDs only.
6. **Automatic restock suggestions:** `maybe_create_restock_suggestion` is skipped when the `procurement` module is disabled.
7. **Container detail (`GET /containers/<id>`):** Filters out items belonging to disabled domains (e.g., `FOOD` items when `food` is disabled).
8. **Home Assistant import & preview:** Now requires `inventory` to be enabled in addition to `integrations`.

---

## 7. Operational Verification Status & Remaining Production Readiness Requirements

- **Operational verification status:** **PARTIAL / NOT VERIFIED ON LIVE POSTGRESQL 16.** All code, scripts, Docker Compose healthcheck, runbook updates, and CI workflows are in place and unit/smoke-verified locally, but live PostgreSQL 16 restore and CI execution have not yet run.
- **Unresolved risks carried forward:**
  - `RewardLedger` still has ORM-only immutability (no PostgreSQL `BEFORE UPDATE OR DELETE` trigger yet; tracked for pre-migration hardening / `PPL-009` follow-up).
  - Concurrent `complete_task_instance` atomic `UPDATE` was unit-tested on SQLite; true multi-connection row-lock contention (`SELECT ... FOR UPDATE`) requires PostgreSQL 16 verification.
  - DB and uploaded-media backup snapshots are taken sequentially (brief consistency window documented in `PRODUCTION_DEPLOYMENT_RUNBOOK.md`).
- **Remaining requirements before deploying Track A or starting People Foundations Increment 1:**
  1. Push to a feature/PR branch (when authorized by the user) and verify green execution of all GitHub Actions jobs (`backend-tests`, `postgres-integration-tests`, `frontend-build`, `browser-smoke-tests`).
  2. Execute `scripts/backup_db.sh --once` and `scripts/verify_restore.sh` against a live PostgreSQL 16 staging/production-equivalent instance and record the verification output.
  3. Complete Product Owner review of `11_PRODUCT_OWNER_REVIEW_PACK.md` before authorizing any People Foundations schema or API work.
