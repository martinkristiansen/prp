# PRP Platform Integrity Release — Baseline & Environment Report (WP-00)

**Date:** 2026-12-06  
**Epic:** `STAB-01` — Platform Stabilization, Security & Data Integrity  
**Baseline Commit:** `f9860ef` (`PPL-061: drop legacy users table, repoint actor FKs to space_memberships & sync Inc 3 docs`)  
**Source Branch:** `main` (synced with `origin/main`)  
**Stabilization Branch:** `stabilization/stab-01-platform-integrity`  
**Status:** WP-00 Complete — Awaiting GATE A Product Owner Approval

---

## 1. Repository State

- **Active branch before WP-00:** `main` at `f9860ef` (`main == origin/main`).
- **Other local branches:** `feat/quick-capture`.
- **Untracked local files preserved untouched:** `docs/.obsidian/` (not modified, deleted, or staged).
- **Isolated stabilization branch:** `stabilization/stab-01-platform-integrity`, branched cleanly from `f9860ef`.
- **Production code modifications during WP-00:** None (`0` tracked files modified).

### Recent Commit Context
| Commit | Summary |
|---|---|
| `f9860ef` | `PPL-061: drop legacy users table, repoint actor FKs to space_memberships & sync Inc 3 docs` |
| `1ab0c15` | `People Foundations Increment 3: memberships, linking, guest expiry, account deletion & ledger triggers` |
| `3bb83ef` | `feat(people): implement People Foundations Increment 2 (passive profiles, lifecycle hooks, OD-02/OD-08/OD-09/OD-22, calm People UI, PG concurrency tests)` |
| `424b283` | `fix(migrations): keep 011/012 Alembic revision IDs within PostgreSQL VARCHAR(32)` |
| `aab6a2d` | `feat(people): implement People Foundations Increment 1 (UserAccount, SpaceMembership, MemberProfile, core /people API, frontend decoupling)` |

> **Important Note on Independent Verification:** Commit `f9860ef` (`PPL-061`) already dropped the legacy `users` table, removed `ensure_identity_records_for_user()`, dropped `reward_ledger.member_id`, and partially migrated `TaskDefinitionModal.tsx`. Consequently, several findings from the earlier static review were **PARTIALLY CONFIRMED** rather than unchanged, while new migration and contract defects introduced or exposed by `015_drop_legacy_users.py` were discovered.

---

## 2. Local Environment & Toolchain

| Component | Detected Version / State | Notes |
|---|---|---|
| Operating System | Windows (`win32`) | PowerShell 5.1 |
| Python | `3.12.10` (`.venv`) | Active project virtualenv |
| Flask / Werkzeug | `3.1.3` / `3.1.9` | Backend web framework |
| SQLAlchemy / Alembic | `2.1.4` / `1.20.0` | ORM & schema migrations |
| Pydantic | `2.14.1` | Schema validation |
| psycopg2-binary | `2.9.13` | PostgreSQL driver |
| pytest / Playwright | `9.1.1` / `1.64.0` | Test & browser automation |
| Node.js / npm | `v24.20.0` / `11.19.0` | Frontend build toolchain |
| Docker | **Not installed** (`CommandNotFoundException`) | Cannot run local PG16 container |
| PostgreSQL (`psql` / service) | **Not installed** | No local PG16 server |
| WSL | `wsl.exe` present (`10.0.19...`) | No Docker/PG daemon configured |

### Explicit Environment Limitations
1. **No local PostgreSQL 16 or Docker daemon:**
   - Multi-connection PostgreSQL concurrency tests (`tests/test_concurrency_pg.py`) **cannot** run locally and are skipped by pytest when `PG_TEST_DATABASE_URL` is unset.
   - Populated-database PostgreSQL 16 Alembic migration tests (`010 -> 015`) and live `pg_dump` / `pg_restore` verification cannot be executed locally on this host; they require either GitHub Actions PostgreSQL 16 CI or a provisioned PostgreSQL 16 environment.
2. **No frontend unit test runner:**
   - `frontend/package.json` defines only `dev`, `build` (`tsc && vite build`), and `preview`. No Vitest/Jest/RTL or ESLint scripts exist.
3. **Static vs. Runtime Verification:**
   - All backend SQLite tests and frontend `tsc`/production build were executed and recorded below.
   - Concurrency races, PG16 migration crash paths, and backup/restore behaviors are **statically verified** in WP-00 and explicitly marked as requiring PG16 runtime reproduction/verification in WP-04 and WP-07.

---

## 3. Baseline Verification Results (Pre-Change)

### 3.1 Backend Test Suite (`.\.venv\Scripts\pytest.exe -v`)
- **Result:** `244 passed, 3 skipped, 0 failed` in `94.98s` (exit code `0`).
- **Skipped Tests (3):**
  - `tests/test_concurrency_pg.py::test_pg_concurrent_task_completion_awards_points_once`
  - `tests/test_concurrency_pg.py::test_pg_concurrent_reward_redemption_prevents_negative_balance`
  - `tests/test_concurrency_pg.py::test_pg_concurrent_last_owner_revocation_preserves_one_owner`
- **Reason for skips:** `PG_TEST_DATABASE_URL` not configured (no local PostgreSQL 16 instance).

### 3.2 Frontend Type Checking (`frontend`: `npx tsc --noEmit`)
- **Result:** **PASS** (exit code `0`, `0` TypeScript errors).

### 3.3 Frontend Production Build (`frontend`: `npm run build`)
- **Result:** **PASS** (exit code `0`, `✓ built in 7.00s`, `1669 modules transformed`).
- **Build Warning:** `dist/assets/index-CZ0OyzMp.js` is `554.88 kB` (`134.96 kB` gzip), exceeding Vite's default `500 kB` chunk size warning limit.

---

## 4. Architecture & Authoritative Models Map

### 4.1 System Architecture
- **Modular Monolith** preserving product principles `P1`–`P4` (Capture first; Capture through action; Maintain through use; Integrate where users already are).
- **Backend:** Flask application factory (`app/__init__.py`, `main.py`), SQLAlchemy 2.x ORM (`app/models/`), Pydantic v2 schemas (`app/schemas/`), service layer (`app/services/`), Blueprint REST API (`app/api/`), core platform security & registries (`app/core/`).
- **Frontend:** React + TypeScript + TailwindCSS + Vite SPA (`frontend/src/`), organized by feature modules (`features/inventory`, `features/tasks`, `features/food`, `features/people`, `features/spaces`, `features/activity`, `components/`, `api/`, `types/`, `i18n/`).
- **Database & Migrations:** PostgreSQL 16 production target, SQLite local dev/unit-test target; 15 Alembic revisions (`migrations/versions/001_initial_schema.py` through `015_drop_legacy_users.py`).

### 4.2 Authoritative Identity, Authorization & Attribution Models (Post-`f9860ef`)
| Domain Concern | Authoritative Model | Key Table / Constraint |
|---|---|---|
| Global Authentication & Account Lifecycle | `UserAccount` (`app/models/identity.py`) | `user_accounts`; partial unique `(identity_provider, subject_id) WHERE subject_id IS NOT NULL`; `status IN ('ACTIVE','SUSPENDED','ERASED')` |
| Space-Scoped Authorization & Audit Actor | `SpaceMembership` (`app/models/identity.py`) | `space_memberships`; composite FK `(space_id, role_id) -> roles(space_id, id)`; `status IN ('ACTIVE','REVOKED')`; `events.actor_id` FK |
| Space-Scoped Participation & Rewards | `MemberProfile` (`app/models/identity.py`) | `member_profiles`; optional `membership_id` (`0..1`); `profile_kind IN ('RESIDENT','GUEST')`; `status IN ('ACTIVE','ARCHIVED','ERASED')` + lazy `EXPIRED` (`OD-21`); `reward_ledger.member_profile_id` NOT NULL |
| Space-Scoped RBAC | `Role` + `ROLE_CAPABILITIES` (`app/core/authorization.py`) | `OWNER` (`space:read/write/import/admin`), `MEMBER` (`space:read/write`), `VIEWER` (`space:read`) |
| Optional Business Modules | `SpaceModule` (`app/core/module_registry.py`) | Core: `auth`, `spaces`, `events`, `media`, `search`, `people`; Optional: `inventory`, `tasks`, `procurement`, `food`, `integrations` |
| Immutable Ledgers | `Event` (`app/models/events.py`), `RewardLedger` (`app/models/tasks.py`) | Append-only ORM hooks + DB triggers (`prevent_event_*`, `prevent_reward_ledger_*`) |

### 4.3 Accepted Governance Documents Reviewed
- `.antigravity/rules.md`
- `docs/PRODUCT_VISION_AND_PRINCIPLES.md`
- `docs/adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md`
- `docs/adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md`
- `docs/adr/ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md`
- `docs/adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md` (Status: Accepted, `D1`–`D7`)
- `docs/discovery/member-profile/01`–`12` (including PO-approved `OD-01`–`OD-22` in `09_OPEN_DECISIONS_AND_RISKS.md`)

### 4.4 CI/CD Configuration Summary (`.github/workflows/ci.yml`)
- **Jobs:**
  1. `backend-tests`: SQLite `pytest` on Python 3.12 (`pip install -r requirements.txt`).
  2. `postgres-concurrency-and-migrations`: PostgreSQL 16 service, `alembic upgrade head && alembic check` on an **empty** DB, `pytest tests/test_concurrency_pg.py`, and `backup_db.sh` + `verify_restore.sh` inside `postgres:16-alpine`.
  3. `frontend-build`: Node 20, `npm ci`, `npm run build`.
  4. `browser-smoke-tests`: SQLite + Flask dev server + unpinned `playwright` running `scripts/e2e_smoke_suite.py`.
- **Notable CI Gaps (tracked in `TECH-003` / `RISK-003`):** No Docker image build/smoke check, no populated-DB PG16 migration upgrade/downgrade test, no frontend unit tests, unpinned `requirements.txt` floors, and `pytest` installed in production container image.
