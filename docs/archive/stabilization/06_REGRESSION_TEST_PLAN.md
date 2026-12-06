# PRP Platform Integrity Release — Regression Test Plan

**Epic:** `STAB-01`  
**Status:** WP-00 Planning Baseline  
**Test Rule:** Every confirmed defect follows Red -> Fix -> Green (failing reproduction test first, smallest coherent fix, passing regression test + neighboring suite + full WP integration run).

---

## 1. Required Test Layers & Execution Environments

| Layer | Runner / Tool | Execution Environment | Current Baseline |
|---|---|---|---|
| Backend Unit & API Integration | `pytest` (SQLite in-memory/file) | Local + CI (`backend-tests`) | 244 passed |
| Authorization Matrix & Cross-Space Isolation | `pytest` (`test_authorization.py`, new `test_stabilization_authz_matrix.py`) | Local + CI | Existing subset passing |
| Identity & Historical Attribution Lifecycle | `pytest` (`test_membership_lifecycle_inc3.py`, new `test_stabilization_identity_lifecycle.py`) | Local + CI | Existing subset passing |
| PostgreSQL 16 Multi-Connection Concurrency | `pytest tests/test_concurrency_pg.py` (`threading.Barrier`, independent connections) | **PG16 CI / Provisioned PG16** *(skipped locally)* | 3 skipped locally |
| Alembic Populated-DB Migration (`010 -> head`) | `pytest` + `alembic upgrade head && alembic check` on PG16 | **PG16 CI** *(missing currently)* | Empty DB only in CI |
| Backup & Restore Verification | `scripts/backup_db.sh` + `scripts/verify_restore.sh` in `postgres:16-alpine` | **PG16 CI** | Partial (missing truncate/DML check) |
| Frontend Typecheck & Production Build | `npx tsc --noEmit && npm run build` | Local + CI (`frontend-build`) | Pass (0 errors) |
| Frontend Unit & Component Regression | Vitest + React Testing Library *(proposed in `DEC-009`)* | Local + CI | **0 tests (missing)** |
| Browser End-to-End Regression | Playwright (`scripts/e2e_smoke_suite.py` + stabilization specs) | Local + CI (`browser-smoke-tests`) | Happy-path OWNER only |

---

## 2. Finding-to-Test Traceability Matrix

| Finding ID | Sev | Target Test File(s) | Test Category | Deterministic Reproduction Strategy |
|---|---|---|---|---|
| `BUG-001` | P0 | `tests/test_stabilization_authz_matrix.py` | Authorization Matrix | Create expired GUEST -> call `/erase`, `/archive`, `/unlink` -> assert all Space endpoints return `403`. |
| `BUG-002` | P1 | `tests/test_stabilization_authz_matrix.py` | API Integration | Expired GUEST calls `GET /api/spaces` (assert Space excluded) and `POST /api/spaces` (assert `403`, 0 Spaces created). |
| `BUG-003` | P0 | `tests/test_stabilization_authz_matrix.py` | Field-Level Authz | Active GUEST `MEMBER` sends `PATCH /people/<self>` with `expires_at`, `household_role`, `eligible_for_rotation` -> assert `403`; `display_name` -> `200`. |
| `BUG-004` | P1 | `tests/test_stabilization_identity_lifecycle.py` | Historical Attribution | Unlink/revoke `KEEP_PASSIVE` Profile A -> attempt `grant_space_membership(link_profile_id=A)` or `/link` to Account B -> assert `409`; reactivate Membership A after Profile A erased -> assert rejected per `DEC-004`. |
| `BUG-005` | P0 | `tests/test_stabilization_authz_matrix.py` | Auth Isolation | In prod proxy mode, send victim `SpaceMembership.id` in `Remote-Subject` & `Remote-User` -> assert `401`; duplicate email across providers -> assert `401` (no cross-provider resolution). |
| `BUG-006` | P1 | `tests/test_stabilization_authz_matrix.py`, `tests/test_concurrency_pg.py` | Authz + PG16 Concurrency | Space with Owner A (active) + Owner B (`SUSPENDED` or expired `GUEST`): attempt demote/revoke/delete Owner A or suspend sole Owner A -> assert `409`; barrier-sync concurrent demote/delete on PG16. |
| `BUG-007` | P1 | `tests/test_concurrency_pg.py`, `tests/test_epic4_food_lifecycle.py` | PG16 Concurrency + Unit | Two independent PG16 connections behind `Barrier(2)` call `consume_food(6.00)` on `10.00` lot -> assert final `quantity >= 0`, sum of `FOOD_CONSUMED` events == `10.00 - final_qty`; repeat for `register_food_waste`, `receive_stock_into_item`, `cook_recipe`, `_deduct_consumable_resources`. |
| `BUG-008` | P1 | `tests/test_concurrency_pg.py`, `tests/test_procurement.py` | PG16 Concurrency + Unit | Two PG16 connections behind `Barrier(2)` call `receive_procurement_item` & `complete_shopping_trip` -> assert exactly 1 succeeds, 1 stock lot created, 1 event; single-thread `PATCH` from `RECEIVED` -> `PURCHASED` returns `400`/`409`. |
| `BUG-009` | P1 | `tests/test_phase3_infra_and_pii.py` | Privacy / Ledger Audit | Execute tasks, redemptions, food consume/waste, inventory, procurement, media upload with sentinel PII strings (`"Alice Secret Medical Note"`) -> assert sentinel absent from ALL new `Event.payload` and `RewardLedger.reason` rows. |
| `BUG-010` | P1 | `tests/test_stabilization_domain_identity.py` | Domain Validation | Pass `REVOKED`/`ARCHIVED`/`EXPIRED`/`ERASED` legacy `member_id`/`assigned_to`/`default_assignee_id` to all 7 task/reward/quest endpoints -> assert `400`/`403` identical to `profile_id` path. |
| `BUG-011` | P2 | `tests/test_stabilization_identity_lifecycle.py` | Identity Lifecycle | Unlink profile -> invoke `create_membership_with_identity` / `grant_space_membership` reactivation -> assert no duplicate `MemberProfile` created and no silent re-link. |
| `BUG-012` | P1 | `tests/test_stabilization_identity_lifecycle.py` | Account Lifecycle | 0-membership `ACTIVE` account, expired `GUEST`, and non-default-Space member call `DELETE /api/auth/account` without `?space_id` -> assert `200` and account erased. |
| `BUG-013` | P1 | `tests/test_hardening_security.py` | Input Validation | Fuzz `DELETE /api/auth/account`, `POST /memberships/<id>/revoke`, `POST /lifecycle/.../create-task` with `false`, `true`, `"false"`, `"true"`, `null`, `[]`, `[1]`, malformed JSON, unknown keys -> assert `400` with zero destructive side effects on invalid inputs. |
| `BUG-014` | P1 | `frontend/src/**/*.test.tsx`, `scripts/e2e_smoke_suite.py` | Frontend Unit + E2E | Render `TaskDefinitionModal`, `TaskCompletionModal`, `RewardsPanel` with linked + passive + archived + expired profiles -> assert canonical `*_profile_id` payloads and OWNER passive redemption/completion. |
| `BUG-015` | P2 | `tests/test_stabilization_domain_identity.py`, `tests/test_concurrency_pg.py` | Accounting + PG16 | Test `redeem_rewards` with empty `actor_role_name` (assert `403`), archived/erased legacy `member_id` (assert `400`), concurrent redeem vs archive/link on PG16. |
| `BUG-016` | P1 | `tests/test_authorization.py` | Admin CLI / Domain | Call `transfer_space_ownership` & CLI `--dry-run` targeting `SUSPENDED`, `REVOKED`, `EXPIRED` guest, and wrong `identity_provider` -> assert rejected; verify `--admin-actor-subject` attribution. |
| `RISK-001` | P0 | `tests/test_concurrency_pg.py` | PG16 Concurrency | Barrier-sync: `complete` vs `snooze`/`claim`/`promote` (assert 0 double rewards); `delete_user_account` vs `change_membership_role`/`grant_space_membership`; `link` vs `revoke`/`erase`; concurrent container/DAG cycle moves. |
| `RISK-002` | P0 | `tests/test_ha_importer.py`, `tests/test_hardening_security.py` | Security / SSRF | Set `HA_TOKEN` env var -> POST `/preview` with attacker `ha_url` and no `ha_token` -> assert `400` (token never sent); test `100.64.0.1` / `100.100.100.200`, `FLASK_ENV=production`, `HTTP_PROXY`, oversized response body -> assert blocked. |
| `RISK-003` | P1 | `tests/test_migrations_pg.py`, `tests/test_backup_reliability.py`, `.github/workflows/ci.yml` | Migration + Backup/Restore | Seed PG16 at `010` with realistic + dirty data -> run pre-flight audit -> upgrade `010 -> head` -> verify row counts & triggers; assert unsafe `013`/`015` downgrade refuses; run `backup_db.sh` + `verify_restore.sh` with negative DML trigger checks. |
| `RISK-004` | P2 | `tests/test_phase3_infra_and_pii.py`, `frontend/src/**/*.test.tsx` | Privacy / UI | Verify erased profile displays localized `"Former member"`, unlinked active passive profile retains name, loading/error state does not mislabel active users, People events render readable text (no raw JSON). |
| `TECH-001` | P2 | `tests/test_contract_cleanup_ppl061.py` | Contract Verification | Assert no unguarded legacy auth fallbacks and normalized domain contracts. |
| `TECH-002` | P1 | `frontend/src/**/*.test.tsx`, `scripts/e2e_smoke_suite.py` | Frontend Unit + E2E | Test Space-switch abort/stale-response discard, fail-closed `enabledModules`, API error banner (not empty state), `VIEWER` read-only UI, destructive confirmations. |
| `TECH-003` | P2 | `.github/workflows/ci.yml`, `tests/test_production_deployment.py` | Build / CI | Verify pinned lockfile, no `pytest` in prod image, Docker build + `/health` smoke check in CI. |
| `DISC-001`–`015` | P1–P3 | Mapped to respective WP test files above | Unit / Integration / Security | Dedicated tests for `FOOD` domain guard (`DISC-004`), incompatible units & `0.00` (`DISC-005`), module guards (`DISC-006`), `RRULE UNTIL=...Z` (`DISC-007`), security headers & JSON 500 (`DISC-008`), `PATCH null` 400s (`DISC-009`), media cleanup (`DISC-012`), frontend URL encoding & `HAImportModal` reset (`DISC-014`). |
