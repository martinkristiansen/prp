# PRP Platform Integrity Release — Implementation Backlog (WP-00 to WP-07)

**Epic:** `STAB-01`  
**Branch:** `stabilization/stab-01-platform-integrity`  
**Current Gate:** **GATE A APPROVED — Implementing WP-05..WP-07**  
**Completed Work Packages:** `WP-00`, `WP-01`, `WP-02`, `WP-03`, `WP-04` (`265 passed, 8 skipped`)

---

## 1. Work Package Ordering & Dependency Rationale

Work packages are ordered strictly by security risk (`P0` elimination first) and architectural dependency:

1. **`WP-00` — Baseline & Verification** *(DONE — Ready for GATE A)*: Baseline tests, independent verification, stabilization docs, decision register.
2. **`WP-01` — Authentication & Authorization Integrity** *(Next after GATE A)*: Eliminates 3 `P0` auth/access bypasses (`BUG-001`, `BUG-003`, `BUG-005`) and fixes last-OWNER & Space creation invariants (`BUG-002`, `BUG-006`, `BUG-016`, `DISC-001`, `DISC-003`, `DISC-011`). All downstream lifecycle and domain checks depend on trustworthy auth/authz.
3. **`WP-02` — Identity & People Lifecycle Integrity**: Fixes `OD-18` historical misattribution (`BUG-004`), unlinked profile recreation (`BUG-011`), 0-membership account deletion (`BUG-012`), profile erasure semantics (`DISC-002`), archived/resident validation (`DISC-010`), and lifecycle concurrency locks (`RISK-001`).
4. **`WP-03` — Domain Identity, Accounting & Ledger Privacy**: Normalizes all legacy domain identifiers (`BUG-010`), strips user free text/PII from new immutable `Event`/`RewardLedger` writes (`BUG-009`), closes residual reward balance/redemption bugs (`BUG-015`), fixes backend historical display (`RISK-004`), `RRULE` timezone crash (`DISC-007`), and backend `TECH-001` cleanup.
5. **`WP-04` — Resource & Task Transaction Integrity**: Eliminates `P0` task resurrection double-rewards (`RISK-001`), fixes concurrent food/inventory/task/recipe consumption (`BUG-007`), duplicate procurement receipt & `PATCH` rewind (`BUG-008`), missing `FOOD` domain guards (`DISC-004`), unit conversion corruption (`DISC-005`), media storage atomicity (`DISC-012`), and hierarchy cycle locks (`RISK-001`/`DISC-013`).
6. **`WP-05` — Integration & Security Hardening**: Eliminates `P0` HA global credential exfiltration & SSRF bypasses (`RISK-002`), fixes destructive payload coercion (`BUG-013`), closes module enforcement gaps (`DISC-006`), adds global security headers & JSON error handlers (`DISC-008`), and fixes `PATCH null` 500s (`DISC-009`).
7. **`WP-06` — Frontend Reliability & Identity Alignment**: Aligns UI with stabilized backend identity/people/reward contracts (`BUG-014`, `TECH-001`), fixes Space-switching races, `AbortController`, fail-open modules, error swallowing, `VIEWER` UI guards, destructive confirmations (`TECH-002`), historical display (`RISK-004`), URL encoding & `HAImportModal` token leak (`DISC-014`), and introduces Vitest regression coverage.
8. **`WP-07` — Release Engineering, Migrations & Recovery**: Hardens migrations `011`–`015` + pre-flight audit + fail-closed downgrades + backup/restore (`RISK-003`), locks Python/Docker/CI builds (`TECH-003`), resolves minor operational/doc drift (`DISC-015`), runs full PG16 + Playwright verification, and prepares **GATE C**.

---

## 2. Detailed Work Package Backlog

### WP-00 — Baseline & Verification
- **Status:** `DONE (Awaiting GATE A Approval)`
- **Deliverables:** Branch `stabilization/stab-01-platform-integrity`, `docs/stabilization/00`–`09`, baseline test/build metrics.

### WP-01 — Authentication & Authorization Integrity
- **Status:** `DONE (SQLite verified; PG16 concurrency pending CI)`
- **Dependencies:** `WP-00`, `DEC-001`, `DEC-002`, `DEC-006`
- **Tasks:**
  - `STAB-101` (`BUG-001`, `DEC-001`): Add `SpaceMembership.access_expires_at` (additive migration + sync on guest create/update) and make `authorize_space_access()` fail-closed on membership expiration regardless of profile `ERASED`/`ARCHIVED`/unlinked state.
  - `STAB-102` (`BUG-002`, `DISC-003`, `DEC-002`): Filter expired memberships out of `GET /api/spaces`; enforce non-expired `RESIDENT` `OWNER`/`MEMBER` eligibility deterministically on `POST /api/spaces`.
  - `STAB-103` (`BUG-003`): Enforce field-level authorization in `update_member_profile()` (`OWNER`-only for `expires_at`, `household_role`, `eligible_for_rotation`; non-`OWNER` self-edit limited strictly to `display_name`).
  - `STAB-104` (`BUG-005`, `DEC-006`): Remove `_resolve_by_uuid()` from production proxy authentication (`app/core/auth.py:313-318, 336-341`); scope legacy email fallback by `identity_provider` and disable by default; remove `GET /api/spaces` fallback into `_resolve_by_uuid()`.
  - `STAB-105` (`BUG-006`, `DISC-001`): Centralize `count_effective_active_owners()` (requiring `SpaceMembership.status == 'ACTIVE'`, `Role.name == 'OWNER'`, `UserAccount.status == 'ACTIVE'`, matching `identity_provider`, non-empty `subject_id`, unexpired non-`GUEST` access); enforce in `change_membership_role`, `revoke_space_membership`, `delete_user_account`, and `set_user_account_status`; forbid granting/promoting `OWNER` on `SUSPENDED` accounts or `GUEST`/`EXPIRED`/`ARCHIVED`/`ERASED` profiles.
  - `STAB-106` (`BUG-016`, `DISC-011`): Align `transfer_space_ownership`, `scripts/transfer_ownership.py` (`--dry-run` + `--admin-actor-subject`), and `bootstrap_production_database` with effective-OWNER & `identity_provider` invariants; enforce `_enforce_account_status` in dev fallback and `space_id` check in `get_actor_id`.
- **Acceptance Criteria:** All 3 P0 auth/access bypasses closed; authorization matrix tests pass; zero regressions in existing 244 tests.

### WP-02 — Identity & People Lifecycle Integrity
- **Status:** `DONE (SQLite verified; PG16 concurrency pending CI)`
- **Dependencies:** `WP-01`, `DEC-003`, `DEC-004`
- **Tasks:**
  - `STAB-201` (`BUG-004`, `DEC-004`): Enforce reverse `OD-18` provenance (unique `(space_id, original_profile_id)` + check that target `MemberProfile` was never bound to a different `SpaceMembership`); reject reactivation of a membership whose `original_profile_id` is `ERASED`.
  - `STAB-202` (`BUG-011`): Guard `create_membership_with_identity` and `grant_space_membership` against recreating or silently re-linking deliberately unlinked profiles when `original_profile_id` is already populated.
  - `STAB-203` (`BUG-012`): Decouple `DELETE /api/auth/account` (and optional global `GET /api/auth/me` behavior) from `authorize_space_access(DEFAULT_SPACE_ID)` by authenticating via `get_current_account(session)` directly.
  - `STAB-204` (`DISC-002`, `DEC-003`): Update `erase_member_profile` to clear `expires_at = None`, unlink `membership_id = None`, apply `DEC-003` membership rule, return idempotent `200 OK` on repeat call, and allow `VIEWER` self-erasure (`space:read` + `OWNER or is_self`).
  - `STAB-205` (`DISC-010`): Reject edits to `ARCHIVED` profiles, reject `expires_at` on `RESIDENT` profiles, and return `effective_profile_status(profile)` in `/people/<id>/export`.
  - `STAB-206` (`RISK-001` [lifecycle]): Apply deterministic `FOR UPDATE` locking (`UserAccount -> Space ASC -> SpaceMembership -> MemberProfile`) to `delete_user_account` (reload memberships after lock!), `set_user_account_status`, and all `people_service`/`privacy_service`/`membership_service` lifecycle transitions; map concurrent `IntegrityError` to `409 Conflict`.
- **Acceptance Criteria:** Historical profile transfer across accounts impossible; 0-membership & expired-guest account deletion works; concurrent lifecycle PG16 tests pass.

### WP-03 — Domain Identity, Accounting & Ledger Privacy
- **Status:** `DONE (SQLite verified; PG16 concurrency pending CI)`
- **Dependencies:** `WP-01`, `WP-02`, `DEC-005`
- **Tasks:**
  - `STAB-301` (`BUG-010`, `TECH-001`): Introduce centralized `resolve_active_participation_profile()` used by all 7 legacy/canonical paths (`create/update_task_definition`, `create_task_instance`, `complete_task_instance`, `claim_task_instance`, `redeem_rewards`, `claim_quest`), verifying `SpaceMembership.status == 'ACTIVE'` and `validate_active_profile()`.
  - `STAB-302` (`BUG-015`): Lock `MemberProfile` `FOR UPDATE` *before* validating active status & `OD-02` ownership in `redeem_rewards`; make `actor_role_name` mandatory fail-closed.
  - `STAB-303` (`BUG-009`, `DEC-005`): Remove user free text (`reason`, `notes`, `title`, `description`, `original_filename`, `kcs_applied`, `item_metadata`, raw `updates`) from new `Event.payload` writes and `RewardLedger.reason` (use structured `reason_code` / non-PII labels); preserve existing append-only rows untouched (`OD-20`).
  - `STAB-304` (`RISK-004` [backend]): Resolve `actor_display_names` for unlinked active passive profiles via `SpaceMembership.original_profile_id` (when non-`ERASED`); stop `GET /api/auth/me` from deriving display name from `email` after profile erasure.
  - `STAB-305` (`DISC-007`): Align `RRULE` timezone handling between `_validate_recurrence_payload` and `compute_next_recurrence_due_at` so `UNTIL=...Z` never crashes with 500.
  - `STAB-306` (`TECH-001` [backend cleanup]): Remove stale docstrings, dead `prof_by_mem_id`, and N+1 legacy profile queries in `app/api/tasks/common.py:336-353`.
- **Acceptance Criteria:** Equivalent legacy and profile IDs yield identical validation; zero free-text PII in new `Event`/`RewardLedger` rows; reward balance/redemption double-spend & fail-open tests pass.

### WP-04 — Resource & Task Transaction Integrity
- **Status:** `DONE (SQLite verified; PG16 concurrency pending CI)`
- **Dependencies:** `WP-03`
- **Tasks:**
  - `STAB-401` (`RISK-001` [task resurrection]): Convert `snooze_task_instance`, `claim_task_instance`, and `promote_due_scheduled_instances` to atomic conditional `UPDATE ... WHERE status NOT IN ('DONE','SKIPPED')` / `WHERE status = 'SCHEDULED'` with `rowcount == 1`.
  - `STAB-402` (`BUG-007`, `DISC-004`): Add `Item.domain == "FOOD"` guards to all food/recipe queries & mutations; lock `Item` rows in deterministic `id ASC` order `FOR UPDATE` in `consume_food`, `register_food_waste` (guard against already `DISPOSED`/`CONSUMED`), `update_food_precision`, `receive_stock_into_item`, `update_item`, `_deduct_consumable_resources`, and `cook_recipe` (atomic `MealPlanEntry` `COOKED` claim + SQL `times_cooked + 1`).
  - `STAB-403` (`BUG-008`): Enforce atomic conditional `UPDATE procurement_items SET status='RECEIVED' WHERE status NOT IN ('RECEIVED','CANCELLED')` in `receive_procurement_item` and `complete_shopping_trip`; block `PATCH` transitions out of terminal `RECEIVED`/`CANCELLED`.
  - `STAB-404` (`DISC-005`): Reject incompatible unit conversions with `400` in `receive_stock_into_item` and `_deduct_consumable_resources`; fix `Decimal("0.00")` falsy fallback (`is not None`) in `recipes/meal_plan.py:188` and precision handling in `unit_service.py`.
  - `STAB-405` (`RISK-001`, `DISC-012`, `DISC-013`): Acquire `Space` `FOR UPDATE` around container & task DAG cycle checks; add DB `ck_containers_no_self_parent`; fix media upload/delete/recipe-cascade storage atomicity and Windows `\` basename stripping.
- **Acceptance Criteria:** Multi-connection PG16 concurrency tests prove zero double-rewards, zero lost inventory updates, zero duplicate procurement receipts, and zero hierarchy cycles.

### WP-05 — Integration & Security Hardening
- **Status:** `BLOCKED ON GATE A`
- **Dependencies:** `WP-01`, `DEC-007`
- **Tasks:**
  - `STAB-501` (`RISK-002`, `DEC-007`): Remove global `HA_URL`/`HOMEASSISTANT_URL`/`HA_TOKEN`/`HOMEASSISTANT_TOKEN` env-var fallbacks from `app/api/integrations.py`; remove `PRP_ALLOW_PRIVATE_HA=1` from `.env.production.example`.
  - `STAB-502` (`RISK-002` [SSRF]): Reject non-global IPs (`not ip.is_global`, blocking `100.64.0.0/10` CGNAT & reserved ranges); align `APP_ENV`/`FLASK_ENV` detection; set `session.trust_env = False`; subclass urllib3 pools instead of global class mutation; enforce response byte cap + total wall-clock timeout; sanitize 500 errors; fix IPv6 literal formatting.
  - `STAB-503` (`BUG-013`): Replace `request.get_json(silent=True) or {}` and `bool(...)` with strict Pydantic `StrictBool` + `extra="forbid"` schemas and explicit JSON parsing on `DELETE /api/auth/account`, `POST /memberships/<id>/revoke`, and `POST /lifecycle/alerts/<id>/create-task`.
  - `STAB-504` (`DISC-006`): Enforce `inventory`/`food` module checks on `receive_procurement_item`, `media` endpoints, `containers` (`("inventory", "food")`), and task template deduction.
  - `STAB-505` (`DISC-008`, `DISC-009`): Add global HTTP security headers (`after_request` + `Caddyfile.example`), global JSON error handlers (404/405/500), fix `main.py` import-order vs `PRP_AUTH_MODE` and SPA `commonpath` check, and reject explicit `null` on non-nullable `PATCH` fields with `400` instead of `500`.
- **Acceptance Criteria:** HA credential exfiltration & CGNAT SSRF tests fail closed; all malformed/coerced destructive payloads return controlled `400`; module boundary tests pass.

### WP-06 — Frontend Reliability & Identity Alignment
- **Status:** `BLOCKED ON GATE A`
- **Dependencies:** `WP-02`, `WP-03`, `WP-05`, `DEC-009`
- **Tasks:**
  - `STAB-601` (`BUG-014`, `TECH-001`): Source task/reward person pickers from Core People (`/people`); never submit `member_id` in `default_assignee_profile_id`; add `beneficiary_profile_id` selector to `TaskCompletionModal`; add OWNER passive-profile selector to `RewardsPanel`; add `profile_id` option to `claimTaskInstance`; pass `spaceId`/`actorDisplayNames` from `ContainerTasksSection`; wire People edit/link/unlink/self-erase + account deletion UI.
  - `STAB-602` (`TECH-002` [races & errors]): Add `AbortSignal` support across `frontend/src/api/*`; guard all `useEffect` fetches on Space switch; fix `App.tsx:287` `loadTree` dependency loop and split `authRewardsSeqRef`; fail-closed on `enabledModules` errors; gate `TodayView`/`ContainerDetail` on `enabledModules`; replace silent `.catch(() => [])` with explicit error states; handle `204` and empty-body headers in `http.ts`.
  - `STAB-603` (`TECH-002` [auth UI & confirmations]): Propagate `canWrite` to `TaskBoardView`, `ContainerHeaderBanner`, `ContainerTasksSection`, `LifecycleAlertsBanner`, `MobileTreeSheet`, `ContainerTree`, and `MediaCaptureControl`; add confirmation dialogs to 1-click destructive actions (`deleteItemTemplate`, `deleteRecipe`, `deleteMealPlanEntry`, `deleteMedia`, `skipTaskInstance`, `archiveSpacePerson`).
  - `STAB-604` (`RISK-004`, `DISC-014`): Fix false `"Former member"` on load/error, `'Assigned'` fallback, `"Unlinked membership"` for erased profiles, and add People/Membership/Module summaries in `activityEventSummary.tsx`; `encodeURIComponent` all path params; clear `HAImportModal` token/state on close/Space switch; fix optimistic Space switch toast & `currentUserBalance` fallback.
  - `STAB-605` (`TECH-002`, `DEC-009`): Add Vitest + React Testing Library regression tests for critical frontend workflows + extend Playwright E2E smoke suite.
- **Acceptance Criteria:** `tsc --noEmit`, `npm run build`, Vitest suite, and Playwright E2E pass.

### WP-07 — Release Engineering, Migrations & Recovery
- **Status:** `BLOCKED ON GATE A`
- **Dependencies:** `WP-01`–`WP-06`, `DEC-008`, `DEC-009`
- **Tasks:**
  - `STAB-701` (`RISK-003`, `DEC-008`): Restore pre-`011` raw-SQL mode in `scripts/migrate_user_identities.py --audit-preflight --strict`; harden `012`/`015` edge cases (or add pre-flight blockers + additive `016` migration); convert unsafe downgrades (`013`/`015`) to explicit fail-closed refusals documenting backup-and-restore; add populated-DB `010 -> head` PG16 CI test.
  - `STAB-702` (`RISK-003` [backup/restore]): Fix `backup_db.sh` fail-closed media check, enhance `verify_restore.sh` (truncate triggers, `alembic_version`, negative DML trigger test), add `PRP_IDENTITY_PROVIDER` to `docker-compose.prod.yml` & `.env*.example`, fix runbook `chown -R 10001:10001 /data` and maintenance-window upgrade procedure.
  - `STAB-703` (`TECH-003`, `DEC-009`): Pin Python deps (`requirements.lock`, split `requirements-dev.txt` so `pytest` is excluded from prod image), pin Docker base image versions, add `.gitattributes` (LF for `.sh`) and tighten `.dockerignore`, add CI Docker build/healthcheck job & pinned `playwright`.
  - `STAB-704` (`DISC-015`): Fix minor operational items (`GET /tasks/instances` mutation review, `/events` DB-side filtering, duplicate `SPACE_MEMBERSHIP_REVOKED` event on already-revoked accounts, sync `.antigravity/rules.md`, `README.md`, and `docs/discovery/member-profile/` status headers).
  - `STAB-705`: Execute complete regression suite (SQLite, PG16 concurrency & migration CI, backup/restore CI, frontend build/Vitest, Playwright E2E) and update `09_RELEASE_READINESS.md` for **GATE C**.
- **Acceptance Criteria:** Zero unresolved P0s; all P1s resolved or PO risk-accepted; full CI green; **GATE C** ready.
