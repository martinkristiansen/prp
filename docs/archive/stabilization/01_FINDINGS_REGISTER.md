# PRP Platform Integrity Release — Verified Findings Register

**Epic:** `STAB-01` — Platform Stabilization, Security & Data Integrity  
**Baseline Commit:** `f9860ef` (`PPL-061: drop legacy users table, repoint actor FKs to space_memberships & sync Inc 3 docs`)  
**Audit Date:** 2026-12-06  
**Verification Note:** Static code verification was performed against HEAD `f9860ef`. Runtime SQLite tests (`244 passed, 3 skipped`) and frontend `tsc`/build were executed; PostgreSQL 16 concurrency, migration, and backup/restore runtime checks are blocked locally by the absence of Docker/PostgreSQL on this host and explicitly marked below.

---

## Executive Summary Table

| ID | Title | Sev | Status | Static vs Runtime | Target WP |
|---|---|---|---|---|---|
| `BUG-001` | Guest expiration bypass via profile erase/archive/unlink | **P0** | CONFIRMED | Static verified | WP-01 |
| `BUG-002` | Expired guest Space enumeration & Space creation as OWNER | **P1** | CONFIRMED | Static verified | WP-01 |
| `BUG-003` | Guest self-renewal of `expires_at` & sensitive profile fields | **P0** | CONFIRMED | Static verified | WP-01 |
| `BUG-004` | Historical identity misattribution (Profile A -> Account B & OD-18 breach) | **P1** | CONFIRMED | Static verified | WP-02 |
| `BUG-005` | Legacy authentication fallback (`_resolve_by_uuid` in prod + unscoped email) | **P0** | CONFIRMED | Static verified | WP-01 |
| `BUG-006` | Ineffective last-OWNER protection (`SUSPENDED`, expired `GUEST`, TOCTOU) | **P1** | CONFIRMED | Static verified (PG race blocked locally) | WP-01 |
| `BUG-007` | Concurrent resource consumption lost updates (`food`, `inventory`, `tasks`, `recipes`) | **P1** | CONFIRMED | Static verified (PG race blocked locally) | WP-04 |
| `BUG-008` | Duplicate procurement receipt (concurrent race + `PATCH` rewind bypass) | **P1** | CONFIRMED | Static verified (PG race blocked locally) | WP-04 |
| `BUG-009` | Personal information & user free text in immutable `Event` & `RewardLedger` | **P1** | CONFIRMED | Static verified | WP-03 |
| `BUG-010` | Legacy identifiers bypass profile validation & active membership check (7 paths) | **P1** | CONFIRMED | Static verified | WP-03 |
| `BUG-011` | Recreation / silent re-link of deliberately unlinked profiles | **P2** | PARTIALLY CONFIRMED | Static verified | WP-02 |
| `BUG-012` | Account deletion (and `/auth/me`) blocked without active Space membership | **P1** | CONFIRMED | Static verified | WP-02 |
| `BUG-013` | Unsafe destructive payload validation (`bool("false")`, malformed JSON `or {}`, 500) | **P1** | CONFIRMED | Static verified | WP-05 |
| `BUG-014` | Passive profile assignment & participation gaps in frontend | **P1** | PARTIALLY CONFIRMED | Static verified | WP-06 |
| `BUG-015` | Inconsistent reward balances (residual post-`f9860ef` defects) | **P2** | PARTIALLY CONFIRMED | Static verified | WP-03 |
| `BUG-016` | Administrative ownership transfer to suspended/revoked/expired/wrong-IdP identities | **P1** | CONFIRMED | Static verified | WP-01 |
| `RISK-001` | Concurrent lifecycle & task transitions (task resurrection double rewards + races) | **P0** | CONFIRMED | Static verified (PG race blocked locally) | WP-02/WP-04 |
| `RISK-002` | Home Assistant global credential exfiltration across Spaces + SSRF bypasses | **P0** | CONFIRMED | Static + Python 3.12 IP runtime check | WP-05 |
| `RISK-003` | Migration `011`–`015` dirty-data crashes, broken pre-flight audit, unsafe downgrades, backup gaps | **P1** | CONFIRMED | Static verified (PG16 blocked locally) | WP-07 |
| `RISK-004` | Historical identity presentation gaps (backend & frontend) | **P2** | PARTIALLY CONFIRMED | Static verified | WP-03/WP-06 |
| `TECH-001` | Remaining legacy identity dependencies post-`f9860ef` | **P2** | PARTIALLY CONFIRMED | Static verified | WP-03/WP-06 |
| `TECH-002` | Frontend reliability (races, no `AbortController`, fail-open modules, UI authz, 0 unit tests) | **P1** | CONFIRMED | Static verified | WP-06 |
| `TECH-003` | Build reproducibility (unpinned Python/Docker/CI, `pytest` in prod image) | **P2** | CONFIRMED | Static verified | WP-07 |
| `DISC-001` | Granting/promoting `OWNER` on `SUSPENDED` account or `GUEST`/`ARCHIVED`/`EXPIRED` profile | **P1** | CONFIRMED | Static verified | WP-01 |
| `DISC-002` | `erase_member_profile` leaves `SpaceMembership` ACTIVE & linked; `VIEWER` blocked from self-erase | **P1** | CONFIRMED | Static verified | WP-02 |
| `DISC-003` | Unexpired `GUEST` can mint permanent Spaces as `OWNER`; non-deterministic Space role lookup | **P2** | REQUIRES PRODUCT DECISION | Static verified | WP-01 |
| `DISC-004` | Food/recipe mutations & matching omit `Item.domain == "FOOD"` guard | **P1** | CONFIRMED | Static verified | WP-04 |
| `DISC-005` | Silent incompatible-unit arithmetic & `Decimal("0.00")` falsy fallback | **P1** | CONFIRMED | Static verified | WP-04 |
| `DISC-006` | Module enforcement gaps (`procurement/receive`, `containers`, `media`, `tasks`) | **P1** | CONFIRMED | Static verified | WP-05 |
| `DISC-007` | `RRULE` aware-validation vs naive-execution timezone crash (500 on completion/skip) | **P2** | CONFIRMED | Static verified | WP-03 |
| `DISC-008` | Missing global HTTP security headers, global JSON 500 handler, `main.py` startup ordering, SPA prefix guard | **P2** | CONFIRMED | Static verified | WP-05 |
| `DISC-009` | Explicit `null` on `PATCH` causes unhandled 500s across items, recipes, tasks, meal plan | **P2** | CONFIRMED | Static verified | WP-05 |
| `DISC-010` | Editing `ARCHIVED` profiles allowed; `RESIDENT` accepts `expires_at`; `/export` returns raw status | **P2** | CONFIRMED | Static verified | WP-02 |
| `DISC-011` | `bootstrap_production_database` missing `identity_provider`/status checks; dev fallback & `get_actor_id` gaps | **P2** | CONFIRMED | Static verified | WP-01 |
| `DISC-012` | Media storage/DB non-atomicity, cascade file orphans on recipe delete, Windows `\` filename leak | **P2** | CONFIRMED | Static verified | WP-04 |
| `DISC-013` | Naive `DateTime` columns & `date.today()` mismatches; missing composite FKs & container self-parent DB check | **P2** | CONFIRMED | Static verified | WP-04/WP-07 |
| `DISC-014` | Unencoded `${spaceId}` URL paths; `HAImportModal` retains token across Space switch; `App.tsx` toast & balance bugs | **P2** | CONFIRMED | Static verified | WP-06 |
| `DISC-015` | Operational & docs drift (`GET` DB mutation, unbounded `/events` scan, N+1, duplicate revoke event, runbook/rules drift) | **P3** | CONFIRMED | Static verified | WP-07 |

---

## Part A — Supplied Findings (`BUG-001` through `BUG-016`)

### BUG-001 — Guest expiration bypass via profile erase, archive, or unlink
- **Finding ID:** `BUG-001`
- **Title:** Guest expiration bypass via profile erase, archive, or unlink
- **Severity:** `P0`
- **Verification status:** `CONFIRMED` (Static verified against HEAD `f9860ef`)
- **Affected components:** `app/core/authorization.py`, `app/services/people_service.py`, `app/services/privacy_service.py`, `app/models/identity.py`
- **Exact file and line references:** `app/core/authorization.py:80-92`; `app/services/people_service.py:43-58, 308-349, 475-524`; `app/services/privacy_service.py:51-57`; `app/models/identity.py:138-153, 222-238`
- **Relevant architectural decisions:** `ADR-0004` (`D1`, `D2`, `OD-21`), `DEC-001`, `DEC-003`
- **Preconditions:** A `GUEST` `MemberProfile` (`expires_at` set) is linked to an `ACTIVE` `SpaceMembership`.
- **Reproduction steps:** (1) Before `expires_at`, a `GUEST` with `MEMBER` role calls `POST /api/spaces/<id>/people/<self>/erase`; OR (2) an `OWNER` archives or unlinks an active/expired `GUEST` profile; (3) after `expires_at`, the guest calls any Space endpoint.
- **Expected behavior:** Once `expires_at <= now`, Space access is permanently denied (`403 Forbidden`) regardless of profile `ARCHIVED`/`ERASED`/unlinked state.
- **Observed behavior:** `effective_profile_status()` returns `"EXPIRED"` only when `profile.status == "ACTIVE"`. `authorize_space_access()` skips expiration when `profile is None` (unlinked) or when status is `"ERASED"`/`"ARCHIVED"`, granting permanent unrestricted access.
- **User impact:** Expired temporary guests retain or regain indefinite household Space access; a guest can self-trigger permanent access via `/erase` with zero `OWNER` interaction.
- **Security or data integrity implications:** Critical authorization bypass (`P0`) breaking time-bounded guest access guarantees.
- **Root cause:** Access expiration is stored exclusively on participation model `MemberProfile` instead of authorization binding `SpaceMembership`, and `authorize_space_access()` fails open on non-`ACTIVE` or missing profiles.
- **Proposed remediation:** Add `SpaceMembership.access_expires_at` (`DEC-001`, additive migration `016`), backfill from linked `GUEST` profiles, enforce expiration directly on `SpaceMembership` in `authorize_space_access()`, and keep fail-closed check on linked `GUEST` profiles.
- **Acceptance criteria:** Erasing, archiving, or unlinking a `GUEST` profile never extends or restores access past `access_expires_at`.
- **Required regression tests:** `tests/test_stabilization_authz_matrix.py` testing expired guest after `/erase`, `/archive`, and `/unlink`.
- **Migration implications:** Additive nullable column `space_memberships.access_expires_at` + backfill in migration `016` (pending `DEC-001`).
- **Dependencies:** `DEC-001`, `DEC-003`
- **Implementation status:** `OPEN`

### BUG-002 — Expired guest Space enumeration and Space creation as OWNER
- **Finding ID:** `BUG-002`
- **Title:** Expired guest Space enumeration and Space creation as OWNER
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/api/spaces.py`, `app/core/auth.py`
- **Exact file and line references:** `app/api/spaces.py:55-119, 122-179`; `app/services/identity_service.py:158-166`
- **Relevant architectural decisions:** `ADR-0004` (`D4`, `OD-21`), `DEC-001`, `DEC-002`
- **Preconditions:** Authenticated `UserAccount` whose only Space access is an expired `GUEST` `MEMBER` membership.
- **Reproduction steps:** (1) Call `GET /api/spaces`; (2) call `POST /api/spaces` with `{"name": "New Space"}`.
- **Expected behavior:** Expired Space is excluded from `GET /api/spaces`; `POST /api/spaces` returns `403 Forbidden`.
- **Observed behavior:** `GET /api/spaces` filters only `SpaceMembership.status == "ACTIVE"` and exposes Space metadata (`name`, counts, `enabled_modules`); `POST /api/spaces` calls `get_current_actor()` (bypassing `authorize_space_access()`), creates a new Space, and mints a permanent `OWNER` + `RESIDENT` membership.
- **User impact:** Expired guests enumerate private Space metadata and escalate to permanent `OWNER` of newly minted Spaces.
- **Security or data integrity implications:** Privilege escalation from expired temporary guest to permanent Space `OWNER` (which also unlocks `space:import` / `RISK-002`).
- **Root cause:** Platform-level Space endpoints check `SpaceMembership.status == "ACTIVE"` without checking guest expiration or `RESIDENT` eligibility.
- **Proposed remediation:** Filter expired memberships in `GET /api/spaces`; enforce deterministic non-expired `RESIDENT` `OWNER`/`MEMBER` check in `POST /api/spaces` (`DEC-002`).
- **Acceptance criteria:** Expired guests see `{"spaces": []}` on `GET /api/spaces` and receive `403` on `POST /api/spaces`.
- **Required regression tests:** `tests/test_stabilization_authz_matrix.py` covering expired guest on `GET /api/spaces` and `POST /api/spaces`.
- **Migration implications:** Benefits from `SpaceMembership.access_expires_at` (`DEC-001`).
- **Dependencies:** `BUG-001`, `DEC-001`, `DEC-002`
- **Implementation status:** `OPEN`

### BUG-003 — Guest self-renewal and unauthorized self-modification of profile fields
- **Finding ID:** `BUG-003`
- **Title:** Guest self-renewal of `expires_at` and unauthorized self-modification of sensitive profile fields
- **Severity:** `P0`
- **Verification status:** `CONFIRMED` (Static verified; `membership_id` is blocked by `extra="forbid"`, but `expires_at`, `household_role`, `eligible_for_rotation` are writable by self)
- **Affected components:** `app/api/people.py`, `app/services/people_service.py`, `app/schemas/people.py`
- **Exact file and line references:** `app/api/people.py:78-94`; `app/schemas/people.py:49-56`; `app/services/people_service.py:253-290`
- **Relevant architectural decisions:** `ADR-0004` (`OD-01`, `OD-09`, `OD-21`), `DEC-001`
- **Preconditions:** Active `GUEST` with `MEMBER` (`space:write`) role.
- **Reproduction steps:** Send `PATCH /api/spaces/<space_id>/people/<own_profile_id>` with `{"expires_at": "2099-12-31T23:59:59Z", "eligible_for_rotation": true, "household_role": "admin"}`.
- **Expected behavior:** Server rejects (`403 Forbidden`) any non-`OWNER` attempt to modify `expires_at`, `household_role`, or `eligible_for_rotation`.
- **Observed behavior:** `update_member_profile()` checks only `is_owner or is_self` and applies all fields in `MemberProfileUpdateInput`, extending `expires_at` indefinitely and even flipping `"EXPIRED"` back to `"ACTIVE"`.
- **User impact:** Any active guest with `MEMBER` role can grant themselves permanent access and alter household role/rotation settings.
- **Security or data integrity implications:** Critical authorization escalation (`P0`).
- **Root cause:** Missing field-level RBAC differentiation between `OWNER` and non-`OWNER` self-edits.
- **Proposed remediation:** Restrict non-`OWNER` self-edit in `update_member_profile()` strictly to `display_name`; reject `expires_at`, `household_role`, and `eligible_for_rotation` from non-`OWNER` callers with `403 Forbidden`; sync `SpaceMembership.access_expires_at` on `OWNER` update.
- **Acceptance criteria:** Non-`OWNER` self-`PATCH` succeeds only for `display_name` and returns `403` for any authorization/governance field.
- **Required regression tests:** `tests/test_stabilization_authz_matrix.py` field-level matrix for `OWNER`, `MEMBER` (self/other), `GUEST` (self), `VIEWER`.
- **Migration implications:** None.
- **Dependencies:** `DEC-001`
- **Implementation status:** `OPEN`

### BUG-004 — Historical identity misattribution across accounts and OD-18 breach
- **Finding ID:** `BUG-004`
- **Title:** Historical identity misattribution (Profile A linked to Account B) and OD-18 breach on reactivation
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/models/identity.py`, `app/services/people_service.py`, `app/services/membership_service.py`, `app/services/privacy_service.py`
- **Exact file and line references:** `app/models/identity.py:112-145, 190-239`; `app/services/people_service.py:427-447, 475-524`; `app/services/membership_service.py:224-246, 268-299, 438-442`; `app/services/privacy_service.py:263-268`
- **Relevant architectural decisions:** `ADR-0004` (`D5`, `OD-18`), `DEC-004`
- **Preconditions:** Human A has `MemberProfile P` linked to `SpaceMembership A` (`A.original_profile_id = P.id`).
- **Reproduction steps:** (1) Unlink `P` (or revoke `A` with `KEEP_PASSIVE`); (2) grant `SpaceMembership B` to Account B with `link_profile_id = P.id` (or call `/link`); OR (3) erase `P` and reactivate `SpaceMembership A`.
- **Expected behavior:** `P` cannot be linked to Account B without an authorized recovery process; reactivating `A` never binds a different profile `Q` (`A.original_profile_id != Q.id`).
- **Observed behavior:** Linking checks only `target_membership.original_profile_id`, never whether `P.id` is already claimed by another membership's `original_profile_id`. Account B inherits Human A's tasks, `RewardLedger` points, and `/people/<P>/export` PII. Reactivating `A` after `P` is erased creates new profile `Q` while leaving `A.original_profile_id = P.id`.
- **User impact:** Silent cross-human transfer of historical participation, reward balances, and personal export data.
- **Security or data integrity implications:** Confidentiality breach (PII export leakage) and integrity violation of `OD-18`.
- **Root cause:** Missing reverse provenance check and missing unique constraint on `space_memberships(space_id, original_profile_id)`.
- **Proposed remediation:** Add partial unique index + composite FK on `(space_id, original_profile_id)` (`DEC-004`), check no other membership owns `profile.id` as `original_profile_id` before linking, and reject reactivation of memberships whose `original_profile_id` is `ERASED`.
- **Acceptance criteria:** Unlinked/revoked `MemberProfile P` can only relink to its original `SpaceMembership A`; cross-account linking returns `409 Conflict`.
- **Required regression tests:** `tests/test_stabilization_identity_lifecycle.py` testing unlink/relink, `KEEP_PASSIVE` revoke -> Account B link, and reactivation after erasure.
- **Migration implications:** Additive partial unique index + FK in migration `016` (pending `DEC-004`).
- **Dependencies:** `DEC-004`, `BUG-011`
- **Implementation status:** `OPEN`

### BUG-005 — Legacy authentication fallback bypasses `(identity_provider, subject_id)` boundary
- **Finding ID:** `BUG-005`
- **Title:** Production `_resolve_by_uuid()` fallback and unscoped email fallback bypass `(identity_provider, subject_id)` isolation
- **Severity:** `P0`
- **Verification status:** `CONFIRMED` (Static verified; legacy `users` table was dropped in `f9860ef`, but `_resolve_by_uuid()` remains active in production proxy mode!)
- **Affected components:** `app/core/auth.py`, `app/api/spaces.py`
- **Exact file and line references:** `app/core/auth.py:24, 93-133, 258-264, 271-278, 313-318, 336-341, 344-352`; `app/api/spaces.py:76`
- **Relevant architectural decisions:** `ADR-0004` (`D1`, `OD-14`), `DEC-006`
- **Preconditions:** Production proxy mode enabled; attacker knows any victim's `SpaceMembership.id` UUID (exposed in `GET /people` and `GET /events`).
- **Reproduction steps:** Send a proxy-authenticated request with `Remote-Subject` or `Remote-User` set to a victim's `SpaceMembership.id` (e.g. from another `identity_provider` or user-controlled username).
- **Expected behavior:** Production authentication resolves strictly via `(PRP_IDENTITY_PROVIDER, subject_id)` and fails closed (`401`) if not found.
- **Observed behavior:** `_resolve_by_subject` returns `None`, then `app/core/auth.py:313-318` and `:336-341` invoke `_resolve_by_uuid()`, matching `SpaceMembership.id` across any `identity_provider` and following `membership.user_account_id` across all Spaces. Non-prod/dev email fallback (`:271-278, 344-352`) also omits `UserAccount.identity_provider` filter and picks non-deterministic `.first()`.
- **User impact:** Potential cross-provider / cross-user account takeover if a proxy forwards user-controlled identifiers or stale dev UUIDs exist.
- **Security or data integrity implications:** Critical authentication boundary bypass (`P0`).
- **Root cause:** Pre-`ADR-0004` UUID and unscoped email fallbacks were retained in production proxy paths.
- **Proposed remediation:** Remove `_resolve_by_uuid()` from production proxy mode completely (`DEC-006`); scope email fallback strictly to `identity_provider` and default `PRP_ALLOW_LEGACY_EMAIL_AUTH=0`; remove `GET /api/spaces` fallback into `_resolve_by_uuid()`.
- **Acceptance criteria:** Passing any `SpaceMembership.id` UUID as `Remote-Subject`/`Remote-User` in proxy mode returns `401 Unauthorized`.
- **Required regression tests:** `tests/test_stabilization_authz_matrix.py` testing UUID spoofing & cross-provider email collision.
- **Migration implications:** None (confirm no production proxy relies on raw membership UUIDs per `DEC-006`).
- **Dependencies:** `DEC-006`
- **Implementation status:** `OPEN`

### BUG-006 — Ineffective last-OWNER protection
- **Finding ID:** `BUG-006`
- **Title:** Last-OWNER checks count suspended accounts and expired guest owners, lack suspension guard, and have TOCTOU race
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified; PG concurrency reproduction blocked locally)
- **Affected components:** `app/services/membership_service.py`, `app/services/privacy_service.py`, `app/services/identity_service.py`
- **Exact file and line references:** `app/services/membership_service.py:55-68, 363, 413`; `app/services/privacy_service.py:203-239`; `app/services/identity_service.py:193-217`
- **Relevant architectural decisions:** `ADR-0004` (`OD-05`, `OD-19`), `DEC-001`
- **Preconditions:** Space has Active Resident Owner A plus Owner B whose account is `SUSPENDED` or whose `GUEST` access is `EXPIRED` (or sole Owner A is suspended via `set_user_account_status`).
- **Reproduction steps:** (1) Demote, revoke, or delete Owner A; OR (2) call `set_user_account_status(owner_a_account_id, "SUSPENDED")`; OR (3) race `delete_user_account` against `change_membership_role` on PG16.
- **Expected behavior:** Operation fails with `409 Conflict` whenever fewer than 1 **effective, authorized** `OWNER` would remain.
- **Observed behavior:** `_count_active_owners` counts only `SpaceMembership.status == "ACTIVE"` + `role == OWNER`, counting suspended accounts and expired guests as valid owners. `set_user_account_status` has zero last-OWNER check. `delete_user_account` reads memberships before acquiring `Space` `FOR UPDATE` locks (TOCTOU).
- **User impact:** Spaces can be permanently locked out of administration with no active `OWNER`.
- **Security or data integrity implications:** Loss of administrative control / denial of governance (`P1`).
- **Root cause:** Duplicate naive owner counts ignoring `UserAccount.status`, `identity_provider`, and guest expiration, plus pre-lock reads.
- **Proposed remediation:** Centralize `count_effective_active_owners()` and invoke it under `UserAccount -> Space ASC` `FOR UPDATE` locks across all role-change, revocation, account-deletion, and suspension paths.
- **Acceptance criteria:** No sequence of sequential or concurrent operations can leave a Space with `0` effective authorized `OWNER`s.
- **Required regression tests:** `tests/test_stabilization_authz_matrix.py` + `tests/test_concurrency_pg.py`.
- **Migration implications:** Uses `SpaceMembership.access_expires_at` (`DEC-001`).
- **Dependencies:** `DEC-001`, `DISC-001`, `RISK-001`
- **Implementation status:** `OPEN`

### BUG-007 — Concurrent resource consumption lost updates and event/inventory divergence
- **Finding ID:** `BUG-007`
- **Title:** Unlocked concurrent resource consumption in food, inventory, tasks, and recipes causes lost updates and event divergence
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified; PG16 multi-connection reproduction blocked locally)
- **Affected components:** `app/services/food_service.py`, `app/services/inventory_service.py`, `app/services/tasks/executions.py`, `app/services/recipes/meal_plan.py`
- **Exact file and line references:** `app/services/food_service.py:463-616, 678-757, 807-859`; `app/services/inventory_service.py:243-372, 375-449`; `app/services/tasks/executions.py:101-227`; `app/services/recipes/meal_plan.py:347-509`
- **Relevant architectural decisions:** `ADR-0004` (`OD-19`)
- **Preconditions:** An `Item` with `quantity = 10.00` (or `MealPlanEntry` not yet `COOKED`) accessed by two concurrent PostgreSQL transactions.
- **Reproduction steps:** Two concurrent PG16 connections call `consume_food(quantity=6.00)` (or `register_food_waste`, `receive_stock_into_item`, `cook_recipe`, or task completion sharing a consumable) simultaneously.
- **Expected behavior:** Serialized row updates with zero lost updates; final `quantity` equals initial quantity minus sum of emitted consumption events; `cook_recipe` and `register_food_waste` are idempotent/guarded against double execution.
- **Observed behavior:** All paths use plain unlocked `select(Item)` + Python arithmetic. Both transactions read `10.00`, write `4.00`, and emit events totaling `12.00` consumed; `register_food_waste` and `cook_recipe` lack terminal-status guards.
- **User impact:** Silent inventory drift, double ingredient deductions on double-click "Cook", and inaccurate waste/consumption analytics.
- **Security or data integrity implications:** Transactional data integrity violation (`P1`); inventory disagrees with immutable `events`.
- **Root cause:** Missing `SELECT ... FOR UPDATE` row locks in deterministic ID order and missing atomic conditional transitions.
- **Proposed remediation:** Lock target `Item` rows ordered by `id ASC` `FOR UPDATE`, compute exact actual deltas under lock, guard `register_food_waste` against `DISPOSED`/`CONSUMED`, and atomically claim `MealPlanEntry` (`WHERE status != 'COOKED'`) + SQL `times_cooked + 1` in `cook_recipe`.
- **Acceptance criteria:** Multi-connection PG16 barrier tests prove zero lost updates and exact equality between persisted quantity deltas and emitted events.
- **Required regression tests:** `tests/test_concurrency_pg.py` (food consume, waste, stock receive, recipe cook, task consumable deduction) + unit tests.
- **Migration implications:** None.
- **Dependencies:** `DISC-004`, `DISC-005`
- **Implementation status:** `OPEN`

### BUG-008 — Duplicate procurement receipt (concurrent race and `PATCH` rewind bypass)
- **Finding ID:** `BUG-008`
- **Title:** Concurrent procurement receipt and `PATCH` status rewind allow duplicate stock lots and double inventory additions
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified; PG16 concurrency reproduction blocked locally; `PATCH` rewind is deterministic single-thread)
- **Affected components:** `app/services/procurement_service.py`, `app/api/procurement.py`
- **Exact file and line references:** `app/services/procurement_service.py:420-421, 512, 576, 606-747, 750-819`
- **Relevant architectural decisions:** `ADR-0004` (`OD-19`)
- **Preconditions:** A `ProcurementItem` in `IN_CART` or `PURCHASED` status.
- **Reproduction steps:** (1) Send two concurrent `POST /procurement/<id>/receive` or `POST /procurement/complete-trip` requests on PG16; OR (2) after receiving, send `PATCH /procurement/<id>` with `{"status": "PURCHASED"}` and call `POST /receive` again.
- **Expected behavior:** Each procurement item can be received into inventory at most once; concurrent or replayed requests fail cleanly (`400`/`409`) without creating duplicate lots/trips/events.
- **Observed behavior:** `receive_procurement_item` and `complete_shopping_trip` use unlocked `select(ProcurementItem)` + Python status checks, creating duplicate `Item` rows, duplicate `ShoppingTrip` rows, orphaned lots, and duplicate events. `update_procurement_item` (`:420-421`) has no state-machine guard and permits rewinding `RECEIVED` -> `PURCHASED`.
- **User impact:** Inflated inventory quantities, duplicate food lots, and duplicate shopping trip history.
- **Security or data integrity implications:** Financial/inventory accounting corruption (`P1`).
- **Root cause:** Missing atomic conditional `UPDATE ... WHERE status NOT IN ('RECEIVED','CANCELLED')` and missing terminal-state guard in `PATCH`.
- **Proposed remediation:** Reuse the `complete_task_instance` atomic conditional `UPDATE` (`rowcount == 1`) pattern in `receive_procurement_item` and `complete_shopping_trip` (locking items in `id ASC` order), and reject `PATCH` status transitions out of `RECEIVED`/`CANCELLED`.
- **Acceptance criteria:** Concurrent receipt/complete-trip tests create exactly 1 stock update and 1 trip; `PATCH` from `RECEIVED` returns `400`/`409`.
- **Required regression tests:** `tests/test_procurement.py` + `tests/test_concurrency_pg.py`.
- **Migration implications:** None.
- **Dependencies:** `BUG-007` (locked `receive_stock_into_item`)
- **Implementation status:** `OPEN`

### BUG-009 — Personal information and user free text embedded in immutable ledgers
- **Finding ID:** `BUG-009`
- **Title:** User-generated free text and potential PII permanently written into append-only `Event.payload` and `RewardLedger.reason`
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified across all ledger write sites)
- **Affected components:** `app/services/event_service.py`, `app/services/tasks/*`, `app/services/food_service.py`, `app/services/inventory_service.py`, `app/services/procurement_service.py`, `app/services/media_service.py`, `app/services/recipes/*`, `app/api/containers.py`, `app/api/spaces.py`
- **Exact file and line references:** `app/services/event_service.py:26-83`; `app/services/tasks/executions.py:90, 335-344, 419-424, 485, 556, 621, 719-727`; `app/services/food_service.py:647, 651, 728, 734`; `app/services/inventory_service.py:125-133, 227-235, 344-355`; `app/services/procurement_service.py:245, 378, 461, 727-733, 812`; `app/services/media_service.py:284`; `app/api/containers.py:235-239, 437-448`
- **Relevant architectural decisions:** `ADR-0003` (`D4`), `ADR-0004` (`D5`, `OD-06`, `OD-17`, `OD-20`), `DEC-005`
- **Preconditions:** User creates/updates domain objects or redeems rewards with personal notes, names, or filenames.
- **Reproduction steps:** Redeem rewards with `reason="Gift for Alice's birthday"`, skip a task with `reason="John is sick"`, waste food with `notes="Bob's allergy"`, or upload `C:\Users\Alice\id.jpg`. Inspect `reward_ledger` and `events`.
- **Expected behavior:** Immutable ledgers store structured `reason_code`, pseudonymous UUIDs, and non-PII facts only (`OD-06`, `OD-17`).
- **Observed behavior:** `RewardLedger.reason` stores verbatim user `reason` (`executions.py:725`) and `task_def.title` (`:341`). `Event.payload` stores verbatim `reason`, `notes`, `kcs_applied`, `original_filename`, `item_metadata`, `updates`, `title`, and `description`. `sanitize_payload()` only filters a small fixed key denylist.
- **User impact:** Personal data entered in free-text fields becomes permanently un-erasable inside append-only DB-triggered tables.
- **Security or data integrity implications:** GDPR / privacy boundary violation (`P1`).
- **Root cause:** Domain services duplicate raw user-authored strings into immutable payloads instead of referencing entity UUIDs and structured codes.
- **Proposed remediation:** Strip free-text fields (`reason`, `notes`, `description`, `original_filename`, `kcs_applied`, arbitrary `item_metadata`, raw `updates` values) from new `Event.payload` writes and store structured non-PII labels/codes in `RewardLedger.reason` (`DEC-005`), keeping existing append-only rows intact (`OD-20`).
- **Acceptance criteria:** Sentinel PII strings submitted to any domain endpoint never appear in newly inserted `events` or `reward_ledger` rows; append-only triggers remain untouched.
- **Required regression tests:** `tests/test_phase3_infra_and_pii.py` sentinel PII sweep across all domain mutations.
- **Migration implications:** None (append-only history preserved per `OD-20`).
- **Dependencies:** `DEC-005`
- **Implementation status:** `OPEN`

### BUG-010 — Legacy identifiers bypass profile validation and active membership checks
- **Finding ID:** `BUG-010`
- **Title:** Legacy `member_id` / `assigned_to` / `default_assignee_id` parameters bypass `validate_active_profile()` and membership `ACTIVE` checks across 7 domain paths
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified across all 7 paths)
- **Affected components:** `app/services/tasks/common.py`, `app/services/identity_service.py`, `app/services/tasks/definitions.py`, `app/services/tasks/executions.py`, `app/services/quest_service.py`
- **Exact file and line references:** `app/services/tasks/common.py:83-91`; `app/services/identity_service.py:177-190`; `app/services/tasks/definitions.py:64-73, 211-225`; `app/services/tasks/executions.py:52-60, 278-291, 596-608, 674-688`; `app/services/quest_service.py:237-249`
- **Relevant architectural decisions:** `ADR-0004` (`D4`, `OD-21`)
- **Preconditions:** A `SpaceMembership` is `REVOKED`, or its linked `MemberProfile` is `ARCHIVED`, `EXPIRED`, or `ERASED`.
- **Reproduction steps:** Pass the legacy `SpaceMembership.id` as `default_assignee_id`, `assigned_to`, or `member_id` to task definition create/update, task trigger, task claim, task complete, reward redeem, or quest claim.
- **Expected behavior:** Identical rejection (`400`/`403`) whether the caller passes the canonical `MemberProfile.id` or legacy `SpaceMembership.id`.
- **Observed behavior:** `_validate_space_foreign_keys()` never checks `SpaceMembership.status == "ACTIVE"`, and `get_linked_profile_id_for_membership()` never calls `validate_active_profile()`. Open tasks are assigned to, and rewards are minted onto or redeemed from, `REVOKED`/`ARCHIVED`/`EXPIRED`/`ERASED` identities.
- **User impact:** Tasks become assigned to erased/revoked members; reward balances of archived/erased profiles can be minted or spent.
- **Security or data integrity implications:** Authorization/lifecycle invariant bypass (`P1`).
- **Root cause:** Legacy parameter branches skip `validate_active_profile()` and `SpaceMembership.status == "ACTIVE"`.
- **Proposed remediation:** Normalize all legacy and profile IDs through a single `resolve_active_participation_profile()` helper that enforces active membership + `validate_active_profile()` before any domain operation.
- **Acceptance criteria:** All 7 domain paths produce identical validation errors for equivalent legacy and canonical IDs across `REVOKED`, `ARCHIVED`, `EXPIRED`, and `ERASED` states.
- **Required regression tests:** `tests/test_stabilization_domain_identity.py`.
- **Migration implications:** None.
- **Dependencies:** `WP-01`, `WP-02`
- **Implementation status:** `OPEN`

### BUG-011 — Recreation or silent re-link of deliberately unlinked profiles
- **Finding ID:** `BUG-011`
- **Title:** `create_membership_with_identity` and `grant_space_membership` recreate or silently re-link deliberately unlinked profiles
- **Severity:** `P2`
- **Verification status:** `PARTIALLY CONFIRMED` (Static verified; `ensure_identity_records_for_user()` was removed in `f9860ef` and bootstrap/transfer no longer recreate profiles for existing memberships, but two service paths still recreate/re-link)
- **Affected components:** `app/services/identity_service.py`, `app/services/membership_service.py`
- **Exact file and line references:** `app/services/identity_service.py:146-172`; `app/services/membership_service.py:260-310`
- **Relevant architectural decisions:** `ADR-0004` (`OD-04`, `OD-18`), `DEC-004`
- **Preconditions:** A `SpaceMembership` had its `MemberProfile` deliberately unlinked (`/unlink` or `KEEP_PASSIVE` revocation), so `membership.original_profile_id` is set while `profile.membership_id` is `None`.
- **Reproduction steps:** (1) Call `create_membership_with_identity()` for that existing membership; OR (2) reactivate the revoked membership via `grant_space_membership()` without `link_profile_id` (especially if `original_profile` was subsequently `ERASED`).
- **Expected behavior:** Existing `original_profile_id` distinguishes intentional unlink/erasure from missing initial data; no duplicate `MemberProfile` is created and no silent un-audited re-link occurs.
- **Observed behavior:** `create_membership_with_identity` unconditionally creates a brand-new duplicate `MemberProfile`. `grant_space_membership` silently re-links `orig_profile` without emitting `MEMBER_PROFILE_LINKED`, or mints a second `MemberProfile` if `orig_profile` was `ERASED` (violating `OD-18`).
- **User impact:** Duplicate people entries and silent reversal of intentional unlink/revocation outcomes.
- **Security or data integrity implications:** Identity duplication and `OD-18` violation (`P2`).
- **Root cause:** Checking only `MemberProfile.membership_id == membership.id` instead of inspecting `membership.original_profile_id`.
- **Proposed remediation:** Guard both functions on `membership.original_profile_id`; never auto-create a new profile when `original_profile_id` is already populated; require explicit `link_profile_id` (matching `original_profile_id`) to relink.
- **Acceptance criteria:** Unlinked/erased memberships never spawn duplicate `MemberProfile` rows on reactivation or identity initialization.
- **Required regression tests:** `tests/test_stabilization_identity_lifecycle.py`.
- **Migration implications:** None.
- **Dependencies:** `BUG-004`, `DEC-004`
- **Implementation status:** `OPEN`

### BUG-012 — Account deletion blocked without active Space membership
- **Finding ID:** `BUG-012`
- **Title:** `DELETE /api/auth/account` (and `GET /api/auth/me`) require active Space authorization in `DEFAULT_SPACE_ID`, blocking 0-membership accounts and expired guests
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/api/auth.py`, `app/core/auth.py`
- **Exact file and line references:** `app/api/auth.py:23-63, 66-88`; `app/core/auth.py:267-280, 320-326, 354-360`
- **Relevant architectural decisions:** `ADR-0004` (`OD-05`, `OD-14`)
- **Preconditions:** An `ACTIVE` `UserAccount` has 0 active `SpaceMembership`s (all revoked), OR only has an expired `GUEST` membership, OR belongs only to a non-default Space and calls `DELETE /api/auth/account` without `?space_id=`.
- **Reproduction steps:** Authenticate as the `UserAccount` and call `DELETE /api/auth/account`.
- **Expected behavior:** Account deletion is a global `UserAccount` lifecycle operation; returns `200 OK` and erases the account (unless sole active `OWNER` of any Space -> `409`).
- **Observed behavior:** `delete_current_user_account()` calls `authorize_space_access(session, space_id, required_capability="space:read")` defaulting to `DEFAULT_SPACE_ID`, returning `404 Space not found`, `401 Unauthorized`, or `403 Expired`.
- **User impact:** Users whose Space access was revoked or expired cannot exercise GDPR self-service account deletion (`OD-05`).
- **Security or data integrity implications:** Privacy/GDPR compliance defect (`P1`).
- **Root cause:** Global account endpoint mistakenly routed through Space-scoped `authorize_space_access()` instead of `get_current_account(session)`.
- **Proposed remediation:** Authenticate `DELETE /api/auth/account` directly via `get_current_account(session)` (rejecting `None` with `401` and `SUSPENDED` with `403`, independent of Space memberships); ensure `delete_user_account()` handles 0 memberships cleanly.
- **Acceptance criteria:** 0-membership accounts, expired guests, and non-default-Space members can delete their own account without `?space_id=`.
- **Required regression tests:** `tests/test_stabilization_identity_lifecycle.py`.
- **Migration implications:** None.
- **Dependencies:** `BUG-013`, `RISK-001`
- **Implementation status:** `OPEN`

### BUG-013 — Unsafe deletion and destructive payload validation
- **Finding ID:** `BUG-013`
- **Title:** Unsafe boolean coercion and silent malformed-JSON fallback on destructive endpoints (`/auth/account`, `/memberships/revoke`, `/lifecycle/create-task`)
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/api/auth.py`, `app/api/memberships.py`, `app/api/lifecycle.py`, `app/schemas/inventory.py`
- **Exact file and line references:** `app/api/auth.py:89-90`; `app/api/memberships.py:112-116`; `app/api/lifecycle.py:88-92`; `app/schemas/inventory.py:501-502`
- **Relevant architectural decisions:** `ADR-0004` (`OD-04`, `OD-05`)
- **Preconditions:** Authenticated caller invoking `DELETE /api/auth/account` or `POST /api/spaces/<id>/memberships/<id>/revoke`.
- **Reproduction steps:** Send `{"erase_linked_profiles": "false"}`, `{"erase_linked_profiles": null}`, `[1]`, malformed JSON `{"erase_linked_profiles": false`, or `{"erase_linked_profile": false}` (typo) to `DELETE /api/auth/account`; send malformed JSON `{"profile_outcome": "KEEP_PASSIVE"` to `/revoke`.
- **Expected behavior:** All invalid types, malformed JSON, non-object bodies, and unknown properties return `400 Bad Request` with zero destructive side effects.
- **Observed behavior:** `bool("false") == True` irreversibly erases all linked profiles; malformed JSON or `[]`/`null`/`false` hits `or {}` and silently executes destructive defaults (erasing profiles / archiving profile); `[1]`/`"abc"` raises unhandled `AttributeError` (`500`); typos are silently ignored.
- **User impact:** Irreversible profile erasure or accidental archival caused by malformed client payloads or typos.
- **Security or data integrity implications:** Unintended irreversible data destruction (`P1`).
- **Root cause:** Use of `request.get_json(silent=True) or {}` and raw Python `bool()` instead of strict JSON parsing and Pydantic `StrictBool` + `extra="forbid"`.
- **Proposed remediation:** Add strict helper requiring empty body or valid JSON object (`dict`), validate `DELETE /api/auth/account` with a Pydantic model using `StrictBool` + `extra="forbid"`, reject malformed JSON on `/revoke` and `/lifecycle/create-task`, and add `extra="forbid"` to `CreateLifecycleTaskRequest`.
- **Acceptance criteria:** Every invalid payload permutation (`"false"`, `"true"`, `null`, `[]`, `[1]`, malformed JSON, unknown keys) returns `400` and mutates zero DB rows; valid `true`/`false`/empty body succeed.
- **Required regression tests:** `tests/test_hardening_security.py` full fuzz matrix on all 3 endpoints.
- **Migration implications:** None.
- **Dependencies:** `BUG-012`
- **Implementation status:** `OPEN`

### BUG-014 — Passive profile assignment and participation gaps in frontend
- **Finding ID:** `BUG-014`
- **Title:** Frontend task definition fallback, missing completion beneficiary selector, and missing passive reward redemption selector
- **Severity:** `P1`
- **Verification status:** `PARTIALLY CONFIRMED` (Static verified; `TaskDefinitionModal.tsx:376` now submits `default_assignee_profile_id`, but legacy fallback & major passive-profile gaps remain across task completion, rewards, claiming, and People modal)
- **Affected components:** `frontend/src/features/tasks/TaskDefinitionModal.tsx`, `frontend/src/components/TaskCompletionModal.tsx`, `frontend/src/components/RewardsPanel.tsx`, `frontend/src/components/ContainerTasksSection.tsx`, `frontend/src/features/people/PeopleManagementModal.tsx`, `frontend/src/types/tasks.ts`, `frontend/src/api/tasks.ts`
- **Exact file and line references:** `TaskDefinitionModal.tsx:132, 200, 291-381, 621-636`; `App.tsx:884, 931`; `ContainerTasksSection.tsx:584-598`; `TaskCompletionModal.tsx` & `types/tasks.ts:138-148`; `RewardsPanel.tsx:99-120, 225-260`; `api/tasks.ts:184-196, 229-248`; `PeopleManagementModal.tsx:165, 690`
- **Relevant architectural decisions:** `ADR-0004` (`D3`, `D4`, `OD-02`)
- **Preconditions:** Space contains linked members, passive profiles (e.g., children), archived profiles, or expired guests.
- **Reproduction steps:** (1) Edit a task assigned to an archived/expired profile in `TaskDefinitionModal` -> silently resets to `null`; (2) complete a task assigned to a passive child in `TaskCompletionModal` -> credits parent instead of child; (3) as `OWNER`, try to redeem a passive child's points in `RewardsPanel` -> impossible.
- **Expected behavior:** All person selectors source from Core People (`/people`), submit canonical `*_profile_id` only, preserve/warn on inactive assignees, allow selecting `beneficiary_profile_id` on task completion, and allow `OWNER` to redeem passive profile rewards.
- **Observed behavior:** `TaskDefinitionModal` sources from `rewardSummary?.members`, falls back to legacy `member_id` inside `default_assignee_profile_id` (`:132, :629`), and omits `spaceId`/`actorDisplayNames` when opened from `ContainerTasksSection`. `TaskCompletionModal` omits `beneficiary_profile_id`. `RewardsPanel` never passes `memberProfileId`. `claimTaskInstance` has no `profile_id` option.
- **User impact:** Passive household members cannot reliably receive points when parents complete tasks for them or redeem earned rewards via the UI.
- **Security or data integrity implications:** Misattributed task completions and reward credits (`P1`).
- **Root cause:** Partial frontend migration from `rewards/summary` legacy `member_id` to Core People `MemberProfile.id`.
- **Proposed remediation:** Wire all task/reward pickers to `/people`, remove `member_id` fallback from `default_assignee_profile_id`, add `beneficiary_profile_id` (defaulting to `instance.assigned_profile_id`) in `TaskCompletionModal`, add `OWNER` passive-profile selector in `RewardsPanel`, pass `spaceId`/`actorDisplayNames` from `ContainerTasksSection`, and expose People edit/link/unlink/self-erase + account deletion UI.
- **Acceptance criteria:** Linked, passive, archived, expired, and unassigned workflows work cleanly end-to-end with zero legacy ID mis-submissions.
- **Required regression tests:** Vitest component tests (`TaskDefinitionModal`, `TaskCompletionModal`, `RewardsPanel`) + Playwright E2E.
- **Migration implications:** None.
- **Dependencies:** `WP-02`, `WP-03`
- **Implementation status:** `OPEN`

### BUG-015 — Inconsistent reward balances (residual post-`f9860ef` defects)
- **Finding ID:** `BUG-015`
- **Title:** Residual reward redemption defects (archived/erased legacy redemption, service fail-open on empty role, pre-lock TOCTOU, erased `original_profile_id` relink corruption)
- **Severity:** `P2` *(downgraded from P1 post-`f9860ef`, which dropped `reward_ledger.member_id` and eliminated dual-column double-spending on PostgreSQL)*
- **Verification status:** `PARTIALLY CONFIRMED` (Static verified; canonical `RewardLedger.member_profile_id` is now single-column with PG `FOR UPDATE`, but 4 residual defects remain)
- **Affected components:** `app/services/tasks/executions.py`, `app/services/membership_service.py`
- **Exact file and line references:** `app/services/tasks/executions.py:629-646, 674-727`; `app/services/membership_service.py:268-298`
- **Relevant architectural decisions:** `ADR-0004` (`OD-02`, `OD-10`, `OD-18`, `OD-19`), `DEC-004`
- **Preconditions:** Archived/erased profile with balance > 0, or service call omitting `actor_role_name`, or concurrent redeem vs archive/link on PG16.
- **Reproduction steps:** (1) Redeem archived/erased profile via legacy `member_id`; (2) call `redeem_rewards(..., actor_role_name="")` for a passive profile; (3) race `redeem_rewards` against `archive_member_profile` or `link_member_profile`.
- **Expected behavior:** Balance and redemption strictly require `ACTIVE` profile validated *after* `FOR UPDATE`, and service fails closed when `actor_role_name` is missing.
- **Observed behavior:** Legacy `member_id` skips `validate_active_profile()` (`:677-688`); `:694` (`if role_upper and role_upper != "OWNER":`) fails open when `actor_role_name` is empty; validation happens *before* `FOR UPDATE` (`:708`) with no re-check.
- **User impact:** Archived/erased balances can be spent via legacy ID; internal service callers without role string bypass `OD-02`.
- **Security or data integrity implications:** Reward accounting inconsistency and `OD-02` bypass (`P2`).
- **Root cause:** Validation ordered before lock acquisition, fail-open boolean expression, and legacy ID branch skipping `validate_active_profile`.
- **Proposed remediation:** Acquire `MemberProfile` `FOR UPDATE` first, re-validate `ACTIVE` + `OD-02` under lock with fail-closed role check, and route legacy `member_id` through `resolve_active_participation_profile()`.
- **Acceptance criteria:** Zero double-spend or inactive-profile redemption across any link/unlink/relink/role combination.
- **Required regression tests:** `tests/test_stabilization_domain_identity.py` + `tests/test_concurrency_pg.py`.
- **Migration implications:** None.
- **Dependencies:** `BUG-004`, `BUG-010`, `DEC-004`
- **Implementation status:** `OPEN`

### BUG-016 — Administrative ownership transfer bypasses domain invariants
- **Finding ID:** `BUG-016`
- **Title:** `transfer_space_ownership` and CLI allow transferring OWNER to suspended, revoked, expired-guest, or wrong-provider identities
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/database.py`, `scripts/transfer_ownership.py`, `app/services/identity_service.py`
- **Exact file and line references:** `app/database.py:215, 277-298, 313`; `scripts/transfer_ownership.py:66-70, 105-150, 159`; `app/services/identity_service.py:90-113`
- **Relevant architectural decisions:** `ADR-0004` (`D1`, `D4`, `OD-07`), `DEC-001`
- **Preconditions:** Target `new_owner_subject` belongs to a `SUSPENDED` account, a `REVOKED` membership, an `EXPIRED` `GUEST`, or a different `identity_provider`.
- **Reproduction steps:** Run `python scripts/transfer_ownership.py --space-id <id> --current-owner-subject <cur> --new-owner-subject <target>` (with or without `--dry-run`).
- **Expected behavior:** CLI enforces the exact same effective-`OWNER` invariants as the REST API, filters by configured `identity_provider`, validates target in `--dry-run`, and honors `--admin-actor-subject`.
- **Observed behavior:** Transfers ownership to `SUSPENDED` accounts and `EXPIRED` guests, silently reactivates `REVOKED` memberships, omits `identity_provider` filter (risking cross-provider lock-out or `MultipleResultsFound`), `--dry-run` skips target validation, and `--admin-actor-subject` is silently ignored (`actor_id` hardcoded to `new_owner.id`).
- **User impact:** Operational recovery script can permanently lock a Space out of administration.
- **Security or data integrity implications:** Administrative privilege/integrity bypass and inaccurate audit attribution (`P1`).
- **Root cause:** CLI helper bypasses centralized membership/effective-OWNER domain validation.
- **Proposed remediation:** Validate target against `get_configured_identity_provider()`, `UserAccount.status == "ACTIVE"`, non-`REVOKED` (or explicit flag), and non-`GUEST`/unexpired profile in both live and `--dry-run` modes; record or reject invalid `--admin-actor-subject`.
- **Acceptance criteria:** Transfer to `SUSPENDED`, `REVOKED`, `EXPIRED` guest, or wrong-provider identity fails cleanly in both live and `--dry-run` runs.
- **Required regression tests:** `tests/test_authorization.py` (ownership transfer matrix).
- **Migration implications:** None.
- **Dependencies:** `BUG-006`, `DEC-001`
- **Implementation status:** `OPEN`

---

## Part B — Additional Risk Investigations (`RISK-001` through `RISK-004`)

### RISK-001 — Concurrent lifecycle and task transitions (task resurrection double rewards & races)
- **Finding ID:** `RISK-001`
- **Title:** Concurrent task resurrection (`snooze`/`claim`/`promote` overwriting `DONE`/`SKIPPED` -> double rewards) and unlocked identity lifecycle / hierarchy races
- **Severity:** `P0`
- **Verification status:** `CONFIRMED` (Static verified; PG16 multi-connection reproduction blocked locally)
- **Affected components:** `app/services/tasks/executions.py`, `app/services/tasks/chaining.py`, `app/services/privacy_service.py`, `app/services/people_service.py`, `app/services/membership_service.py`, `app/services/identity_service.py`, `app/api/containers.py`
- **Exact file and line references:** `app/services/tasks/executions.py:451-475, 578-611, 674-714`; `app/services/tasks/chaining.py:15-96, 118-155`; `app/services/privacy_service.py:23-72, 195-240`; `app/services/people_service.py:236-305, 308-349, 352-389, 392-524`; `app/services/membership_service.py:148-180`; `app/services/identity_service.py:193-217`; `app/api/containers.py:38-104, 381-393`
- **Relevant architectural decisions:** `ADR-0004` (`OD-16`, `OD-19`)
- **Preconditions:** Two concurrent PostgreSQL transactions operating on the same `TaskInstance`, `UserAccount`, `MemberProfile`, `Container`, or `TaskFollowUpRule`.
- **Reproduction steps:** (1) Barrier-sync `complete_task_instance` vs `snooze_task_instance` / `claim_task_instance` / `GET /tasks/instances` (`promote_due_scheduled_instances`) -> closed task reverts to `SNOOZED`/`OPEN` and can be completed twice; (2) race `delete_user_account` vs `change_membership_role` / `grant_space_membership`; (3) race `link_member_profile` vs `revoke`/`erase`; (4) race concurrent `PATCH /containers` `A->B` and `B->A`.
- **Expected behavior:** Atomic conditional transitions prevent resurrecting closed tasks; deterministic `FOR UPDATE` locking serializes lifecycle and hierarchy mutations without stale reads, orphaned Spaces, or 500 `IntegrityError`s.
- **Observed behavior:** `snooze`/`claim`/`promote` execute plain unlocked ORM writes that overwrite `DONE`/`SKIPPED`; `delete_user_account` loads memberships before `Space` locks and never locks `UserAccount`; `MemberProfile` lifecycle mutations and cycle checks acquire zero locks.
- **User impact:** Double reward issuance, double inventory deduction, Space lockout, GDPR erasure gaps, cyclic hidden containers, and 500 errors.
- **Security or data integrity implications:** Critical transactional integrity and accounting defect (`P0`).
- **Root cause:** Inconsistent adoption of atomic conditional `UPDATE` and lack of a unified lock-ordering policy.
- **Proposed remediation:** Apply `04_CONCURRENCY_AND_INTEGRITY.md` lock hierarchy (`UserAccount -> Space ASC -> SpaceMembership -> MemberProfile -> Domain`), convert `snooze`/`claim`/`promote` to atomic conditional `UPDATE`, lock `Space` around cycle checks, and map concurrent `IntegrityError` to `409 Conflict`.
- **Acceptance criteria:** Multi-connection PG16 barrier tests pass with zero double rewards, zero sole-OWNER bypasses, zero stale lifecycle mutations, and zero cycles.
- **Required regression tests:** `tests/test_concurrency_pg.py` expanded with barrier tests for every race pair.
- **Migration implications:** None.
- **Dependencies:** `BUG-006`, `BUG-007`, `BUG-008`
- **Implementation status:** `OPEN`

### RISK-002 — Integration credential isolation and SSRF hardening
- **Finding ID:** `RISK-002`
- **Title:** Global `HA_URL`/`HA_TOKEN` env-var fallback permits cross-Space credential exfiltration; SSRF bypass via CGNAT (`100.64.0.0/10`), `FLASK_ENV` mismatch, unbounded responses, and `urllib3` global mutation
- **Severity:** `P0`
- **Verification status:** `CONFIRMED` (Static verified; Python 3.12 runtime verified `ipaddress.ip_address('100.64.0.1')` has `is_private=False, is_global=False`)
- **Affected components:** `app/api/integrations.py`, `app/services/ha_importer.py`, `.env.production.example`
- **Exact file and line references:** `app/api/integrations.py:41-47, 100-103`; `app/services/ha_importer.py:51-53, 75-105, 188, 195-196, 223, 276-294, 378-488`; `.env.production.example:63-65`
- **Relevant architectural decisions:** `ADR-0001`, `DEC-007`
- **Preconditions:** Server configured with `HA_TOKEN`/`HOMEASSISTANT_TOKEN` env var; attacker holds `space:import` (`OWNER`) in any Space (obtainable by any `MEMBER` via `POST /api/spaces`).
- **Reproduction steps:** (1) `POST /api/spaces/<attacker_space>/integrations/homeassistant/preview` with `{"ha_url": "https://attacker.example"}` and omit `ha_token` -> server transmits `Authorization: Bearer <HA_TOKEN>` to attacker; (2) supply `http://100.64.0.1:8123` or `http://100.100.100.200` -> bypasses `validate_ha_destination_ip`; (3) set `FLASK_ENV=production` without `APP_ENV` -> relaxes SSRF to dev mode.
- **Expected behavior:** Server credentials are never sent to user-supplied URLs or shared across Spaces; all non-global IPs (including CGNAT/reserved) are blocked; responses are size- and deadline-capped; `trust_env=False`; no global `urllib3` mutation.
- **Observed behavior:** `integrations.py:41-42` combines user `ha_url` with server `HA_TOKEN`; `validate_ha_destination_ip` omits `not ip.is_global` and `ip.is_reserved`; `ha_importer.py` ignores `FLASK_ENV`; `trust_env=True` honors `HTTP_PROXY`; unbounded response reads can OOM workers; `SafeHAPoolManager` mutates global `urllib3` pool classes; 500 leaks raw exception text.
- **User impact:** Full theft of server Home Assistant Long-Lived Access Token, cross-Space HA access, and SSRF into Tailscale/CGNAT/cloud metadata networks.
- **Security or data integrity implications:** Critical credential exfiltration and SSRF (`P0`).
- **Root cause:** Global env-var fallback in multi-Space endpoint and incomplete IP/HTTP client hardening.
- **Proposed remediation:** Remove all global `HA_URL`/`HA_TOKEN` env-var fallbacks (`DEC-007`), enforce `not ip.is_global`, align `APP_ENV`/`FLASK_ENV`, set `session.trust_env = False`, subclass `urllib3` pools, enforce byte cap + wall-clock deadline, sanitize 500 errors, fix IPv6 literal formatting, and remove `PRP_ALLOW_PRIVATE_HA=1` from `.env.production.example`.
- **Acceptance criteria:** Missing `ha_url` or `ha_token` in payload returns `400` regardless of env vars; CGNAT/reserved/proxy/oversized responses are rejected cleanly.
- **Required regression tests:** `tests/test_ha_importer.py`, `tests/test_hardening_security.py`.
- **Migration implications:** None (deployment config update in `.env.production.example`).
- **Dependencies:** `DEC-007`
- **Implementation status:** `OPEN`

### RISK-003 — Migration `011`–`015` upgrade hazards, unsafe downgrades, and backup/restore gaps
- **Finding ID:** `RISK-003`
- **Title:** Automatic zero-soak `011->015` drop, broken pre-`011` pre-flight audit, dirty-data upgrade crashes, unsafe `015`/`013` downgrades, and backup/restore defects
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified; PG16 populated upgrade/restore runtime blocked locally)
- **Affected components:** `migrations/versions/011`–`015`, `migrations/env.py`, `app/services/identity_service.py`, `scripts/migrate_user_identities.py`, `scripts/entrypoint.prod.sh`, `scripts/backup_db.sh`, `scripts/verify_restore.sh`, `docker-compose.prod.yml`, `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md`
- **Exact file and line references:** `migrations/versions/012_backfill_identity_and_people.py:180-186, 237-239, 299-301, 312-314`; `013_passive_rewards.py:65-69`; `015_drop_legacy_users.py:147-276, 354-472`; `app/services/identity_service.py:220-336`; `scripts/entrypoint.prod.sh:48`; `scripts/backup_db.sh:88-108`; `scripts/verify_restore.sh:51-56, 78-93`; `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md:14, 174-181, 208-219`; `docker-compose.prod.yml:32-51`
- **Relevant architectural decisions:** `ADR-0004` (`D6`, `OD-10`, `OD-12`, `OD-13`), `DEC-008`
- **Preconditions:** Upgrading a pre-`011` database with historical/dirty data, or attempting Alembic downgrade after passive rewards/revocations, or restoring media from backup.
- **Reproduction steps:** (1) Run `migrate_user_identities.py --audit-preflight` on a pre-`011` DB -> `UndefinedTable` crash; (2) upgrade dirty data (cross-space `role_id` or `events.actor_id`, unlinked `reward_ledger`, whitespace `subject_id`) -> `015` crashes mid-upgrade; (3) downgrade `015 -> 014` -> wipes all task assignments and re-grants access to `REVOKED`/`SUSPENDED` accounts; (4) restore media per runbook -> `root:root` ownership breaks `prp-app` (`uid=10001`).
- **Expected behavior:** Pre-flight audit validates pre-`011` DBs; populated PG16 `010->head` upgrade is tested in CI; unsafe downgrades fail closed; backup fails closed on missing media dir; restore verifies truncate triggers, `alembic_version`, negative DML, and `10001:10001` ownership; `PRP_IDENTITY_PROVIDER` is configured explicitly.
- **Observed behavior:** See `docs/stabilization/08_MIGRATION_AND_RECOVERY.md` for full evidence breakdown.
- **User impact:** Failed production upgrades, silent security regression on downgrade, and broken media permissions after disaster recovery.
- **Security or data integrity implications:** Upgrade/recovery failure and access re-grant on downgrade (`P1`).
- **Root cause:** Premature merge of `015_drop_legacy_users` into `head` without pre-`011` audit preservation, populated PG16 CI testing, or fail-closed downgrade guards.
- **Proposed remediation:** Implement `WP-07` (`STAB-701`, `STAB-702`) per `DEC-008` and `08_MIGRATION_AND_RECOVERY.md`.
- **Acceptance criteria:** Populated PG16 `010 -> head` CI test passes; unsafe downgrades refuse cleanly; hardened `backup_db.sh` & `verify_restore.sh` pass in PG16 CI.
- **Required regression tests:** `tests/test_migrations_pg.py`, `tests/test_backup_reliability.py`, `.github/workflows/ci.yml`.
- **Migration implications:** Hardening of `012`/`013`/`015` guards + additive `016`.
- **Dependencies:** `DEC-008`
- **Implementation status:** `OPEN`

### RISK-004 — Historical identity presentation gaps (backend and frontend)
- **Finding ID:** `RISK-004`
- **Title:** Unlinked active passive profiles lose display name in activity feed; `/auth/me` email fallback after erasure; frontend mislabels active/erased users and dumps raw JSON for People events
- **Severity:** `P2`
- **Verification status:** `PARTIALLY CONFIRMED` (Static verified; backend properly avoids `email`/`subject_id` fallback on `/people`, `/events`, `/tasks`, `/rewards/summary`, but 5 presentation defects remain)
- **Affected components:** `app/services/people_service.py`, `app/api/auth.py`, `frontend/src/App.tsx`, `frontend/src/features/activity/ActivityFeed.tsx`, `frontend/src/features/activity/activityEventSummary.tsx`, `frontend/src/features/tasks/TaskReadyTab.tsx`, `frontend/src/features/people/PeopleManagementModal.tsx`
- **Exact file and line references:** `app/services/people_service.py:160-162`; `app/api/auth.py:44-48`; `frontend/src/App.tsx:147, 344, 354`; `ActivityFeed.tsx:341-345`; `TaskReadyTab.tsx:105-111`; `PeopleManagementModal.tsx:450`; `activityEventSummary.tsx:463-469`
- **Relevant architectural decisions:** `ADR-0003` (`D4`), `ADR-0004` (`OD-08`, `OD-18`, `OD-20`)
- **Preconditions:** Profile unlinked (`KEEP_PASSIVE`), erased, or `/people` fetch loading/failing.
- **Reproduction steps:** (1) Revoke membership with `KEEP_PASSIVE` -> historical events show `"Former member"` instead of active passive profile's name; (2) fail `/people` fetch -> all active users' events show `"Former member"`; (3) view `MEMBER_PROFILE_*`/`SPACE_MEMBERSHIP_*` events in `ActivityFeed` -> raw JSON with UUIDs.
- **Expected behavior:** Erased profiles consistently display localized `"Former member"`; unlinked active passive profiles retain display name via `original_profile_id`; loading/error states never mislabel active users; People/Membership events render human-readable summaries.
- **Observed behavior:** `people_service.py:162` sets `actor_display_names[mem.id] = None` on unlink; `auth.py:47` derives display name from `user.email` after erasure; frontend falls back to `"Former member"` when `actorDisplayNames` is `{}`; `TaskReadyTab` uses hardcoded `'Assigned'`; `PeopleManagementModal` shows `"Unlinked membership"` for erased linked profiles; `activityEventSummary` dumps raw JSON.
- **User impact:** Confusing/misleading activity history and accidental raw UUID exposure in UI.
- **Security or data integrity implications:** Privacy/attribution presentation inaccuracy (`P2`; compounded by `BUG-009` free-text PII).
- **Root cause:** Missing `original_profile_id` lookup for unlinked active profiles and incomplete frontend state/event formatting.
- **Proposed remediation:** Resolve non-`ERASED` `original_profile_id` in `list_space_people`; remove email derivation fallback for erased profiles in `/auth/me`; fix all 4 frontend presentation bugs in `WP-06`.
- **Acceptance criteria:** All erased/archived/unlinked/loading states render accurately in backend responses and frontend UI.
- **Required regression tests:** `tests/test_phase3_infra_and_pii.py` + frontend Vitest tests.
- **Migration implications:** None.
- **Dependencies:** `BUG-009`, `WP-03`, `WP-06`
- **Implementation status:** `OPEN`

---

## Part C — Technical Debt Investigations (`TECH-001` through `TECH-003`)

### TECH-001 — Remaining legacy identity dependencies post-`f9860ef`
- **Finding ID:** `TECH-001`
- **Title:** Remaining legacy identity fields, routes, N+1 queries, and frontend compatibility bindings after `users` table drop (`PPL-061`)
- **Severity:** `P2`
- **Verification status:** `PARTIALLY CONFIRMED` (Static verified; `users` table & `User` ORM removed in `f9860ef`, remaining surface mapped in `03_IDENTITY_CONTRACT.md`)
- **Affected components:** `app/core/auth.py`, `app/core/authorization.py`, `app/schemas/tasks.py`, `app/schemas/events.py`, `app/api/tasks/*`, `app/services/tasks/*`, `app/services/identity_service.py`, `app/services/quest_service.py`, `frontend/src/types/*`, `frontend/src/api/tasks.ts`, `frontend/src/features/*`
- **Exact file and line references:** Full categorized inventory in `docs/stabilization/03_IDENTITY_CONTRACT.md` Section 3 (incl. `app/api/tasks/common.py:336-353`, `app/schemas/tasks.py:193-433`, `frontend/src/types/tasks.ts:77-235`).
- **Relevant architectural decisions:** `ADR-0004` (`D1`–`D6`)
- **Preconditions:** Normal API/UI operation post-`f9860ef`.
- **Reproduction steps:** Inspect schema/service/frontend code paths listed in `03_IDENTITY_CONTRACT.md`.
- **Expected behavior:** Authoritative `UserAccount`/`SpaceMembership`/`MemberProfile` contracts with normalized legacy aliases and no N+1 lookup overhead or stale docstrings.
- **Observed behavior:** Legacy `member_id`/`assigned_to`/`default_assignee_id` bypass validation (`BUG-010`), `api/tasks/common.py:336-353` runs 2 extra DB queries per `TaskDefinition`, and frontend types still center on `actor_id`/`member_id`.
- **User impact:** Maintenance friction, subtle ID mismatches (`BUG-010`/`BUG-014`), and unnecessary DB queries.
- **Security or data integrity implications:** Drives `BUG-005` and `BUG-010` (`P2` debt once those P0/P1 defects are closed).
- **Root cause:** Incremental migration left dual input/output contracts and stale helpers.
- **Proposed remediation:** Execute controlled 4-step cleanup in `03_IDENTITY_CONTRACT.md` Section 4 without destructive schema changes.
- **Acceptance criteria:** Normalized domain participation helper, eliminated N+1 legacy queries, updated frontend contracts, cleaned docstrings.
- **Required regression tests:** `tests/test_contract_cleanup_ppl061.py`, `tests/test_stabilization_domain_identity.py`.
- **Migration implications:** None.
- **Dependencies:** `BUG-005`, `BUG-010`, `BUG-014`
- **Implementation status:** `OPEN`

### TECH-002 — Frontend reliability, request cancellation, auth-aware UI, and missing unit tests
- **Finding ID:** `TECH-002`
- **Title:** Frontend Space-switching races, zero `AbortController`, `App.tsx` tree re-fetch loop, fail-open modules, silent error swallowing, missing `VIEWER` UI guards, 1-click deletes, and 0 unit tests
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified across entire `frontend/src/`)
- **Affected components:** `frontend/src/App.tsx`, `frontend/src/api/http.ts`, all `frontend/src/api/*.ts`, `TodayView.tsx`, `TaskBoardView.tsx`, `FoodView.tsx`, `ProcurementView.tsx`, `ContainerDetail.tsx`, `ContainerTasksSection.tsx`, `LifecycleAlertsBanner.tsx`, `MediaCaptureControl.tsx`, `PeopleManagementModal.tsx`, `frontend/package.json`
- **Exact file and line references:** `App.tsx:114, 158, 258-380, 801-863, 929-939`; `TodayView.tsx:77-101`; `TaskBoardView.tsx:119-156`; `FoodView.tsx:121-149, 359`; `ProcurementView.tsx:135-192`; `ContainerDetail.tsx:331-343, 524-530, 571`; `http.ts:6-11, 57`; `ItemTemplatesModal.tsx:634-646`; `RecipeModal.tsx:591-600`; `MealPlanEntryModal.tsx:243-251`; `MediaCaptureControl.tsx:248-258`; `TaskReadyTab.tsx:189-196`; `PeopleManagementModal.tsx:669-677`; `frontend/package.json:7-11`
- **Relevant architectural decisions:** `ADR-0003` (`D2`), `DEC-009`
- **Preconditions:** Multi-Space switching, API error/outage, disabled modules, or `VIEWER` login.
- **Reproduction steps:** (1) Switch Spaces rapidly -> stale Space A data overwrites Space B UI/badges; (2) click any container -> `App.tsx:287` re-fetches full container tree; (3) return 500 on `/auth/me` -> `enabledModules` fails open to `ALL_SPACE_MODULES`; (4) return 500 on `TodayView` -> renders "No alerts / Empty"; (5) log in as `VIEWER` -> write buttons visible everywhere and trigger 403s.
- **Expected behavior:** Cancellable requests (`AbortController`), deterministic Space-switch state, fail-closed modules, visible error banners, `VIEWER`-aware read-only UI, confirmations on destructive actions, and automated frontend regression tests.
- **Observed behavior:** Zero `AbortController`, shared `authRewardsSeqRef` cancelling auth loads, widespread `.catch(() => [])`, missing `canWrite` propagation across 8+ components, 6 unconfirmed 1-click destructive actions, and 0 frontend unit tests.
- **User impact:** Cross-Space UI data bleed, misleading empty states during outages, broken `VIEWER` UX, and accidental 1-click deletions.
- **Security or data integrity implications:** Cross-Space client-side data display bleed and accidental data deletion (`P1`).
- **Root cause:** Missing request lifecycle management, optimistic defaults, and lack of frontend test harness.
- **Proposed remediation:** Execute `WP-06` (`STAB-602`, `STAB-603`, `STAB-605`).
- **Acceptance criteria:** Space switches abort stale fetches; API errors display error banners; `VIEWER` sees read-only UI; destructive deletes confirm; Vitest + Playwright pass.
- **Required regression tests:** New Vitest + RTL suite + extended `scripts/e2e_smoke_suite.py`.
- **Migration implications:** None (`devDependencies` only per `DEC-009`).
- **Dependencies:** `DEC-009`, `BUG-014`
- **Implementation status:** `OPEN`

### TECH-003 — Reproducible builds and CI/production parity
- **Finding ID:** `TECH-003`
- **Title:** Unpinned Python dependencies (`>=`), `pytest` shipped in prod image, unpinned Docker tags & `playwright`, missing CI Docker build/smoke validation, CRLF script issues
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `requirements.txt`, `Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml`, `.github/workflows/ci.yml`, `.dockerignore`, `frontend/package.json`
- **Exact file and line references:** `requirements.txt:1-12`; `Dockerfile:4, 17, 30-34, 41-43, 56`; `docker-compose.yml:3`; `docker-compose.prod.yml:3, 61, 80`; `.github/workflows/ci.yml:25, 39, 63, 70, 114, 143, 169, 181-182`; `.dockerignore:1-22`
- **Relevant architectural decisions:** `DEC-009`
- **Preconditions:** Rebuilding container images or running CI across time.
- **Reproduction steps:** Inspect `requirements.txt`, `Dockerfile`, and `.github/workflows/ci.yml`.
- **Expected behavior:** Deterministic locked Python & npm builds, no test dependencies in production image, pinned Docker base tags, LF line endings via `.gitattributes`, and CI validation of Docker build + `/health`.
- **Observed behavior:** `requirements.txt` uses unpinned `>=` floors and includes `pytest>=8.0.0` in prod runtime; `node:20-alpine`, `python:3.12-slim`, `postgres:16-alpine`, and `playwright` are floating; `Dockerfile` is never built in CI; `.dockerignore` omits `uploads/`, `tests/`, `docs/`; `entrypoint.prod.sh` has CRLF.
- **User impact:** Non-reproducible production builds and undetected container startup regressions.
- **Security or data integrity implications:** Supply-chain drift and unnecessary prod attack surface (`P2`).
- **Root cause:** Early MVP packaging carried forward without lockfiles or container CI checks.
- **Proposed remediation:** Execute `WP-07` (`STAB-703`) per `DEC-009`.
- **Acceptance criteria:** Locked Python deps, `pytest` absent from prod image, pinned Docker tags, `.gitattributes` LF rules, CI Docker build + healthcheck green.
- **Required regression tests:** `.github/workflows/ci.yml` Docker build job + `tests/test_production_deployment.py`.
- **Migration implications:** None.
- **Dependencies:** `DEC-009`
- **Implementation status:** `OPEN`

---

## Part D — Independent Discoveries (`DISC-001` through `DISC-015`)

### DISC-001 — Granting/promoting `OWNER` on `SUSPENDED` account or `GUEST`/`ARCHIVED`/`EXPIRED` profile
- **Finding ID:** `DISC-001`
- **Title:** `grant_space_membership`, `link_member_profile`, and `change_membership_role` allow granting/promoting `OWNER` on `SUSPENDED` accounts or `GUEST`/`ARCHIVED`/`EXPIRED`/`ERASED` profiles
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/membership_service.py`, `app/services/people_service.py`
- **Exact file and line references:** `app/services/membership_service.py:165-170, 222-246, 346-369`; `app/services/people_service.py:422-460`
- **Relevant architectural decisions:** `ADR-0004` (`D4`, `OD-01`), `DEC-001`
- **Preconditions:** Existing `SUSPENDED` `UserAccount` or `GUEST`/`ARCHIVED`/`EXPIRED`/`ERASED` `MemberProfile`.
- **Reproduction steps:** Grant `OWNER` membership to a `SUSPENDED` account or promote a `GUEST` member to `OWNER` via `PATCH /memberships/<id>/role`.
- **Expected behavior:** Reject (`400`/`409`) granting/promoting `OWNER` on non-`ACTIVE` accounts or `GUEST`/inactive profiles; reject linking `ARCHIVED`/`EXPIRED` profiles.
- **Observed behavior:** Allowed without validation, compounding `BUG-006` (creating non-functional owners) and `BUG-001`.
- **User impact:** Space can be locked out of administration if real owner subsequently leaves.
- **Security or data integrity implications:** Authorization invariant violation (`P1`).
- **Root cause:** Missing target account/profile state validation in membership grant/role-change/link services.
- **Proposed remediation:** Enforce active account + `RESIDENT`/`ACTIVE` profile checks when granting/promoting `OWNER` and active profile check on link (`STAB-105`).
- **Acceptance criteria:** Attempting to grant/promote `OWNER` to suspended/guest/expired/archived/erased identity returns `400`/`409`.
- **Required regression tests:** `tests/test_stabilization_authz_matrix.py`.
- **Migration implications:** None.
- **Dependencies:** `BUG-006`, `DEC-001`
- **Implementation status:** `OPEN`

### DISC-002 — `erase_member_profile` leaves `SpaceMembership` ACTIVE & linked; `VIEWER` blocked from self-erasure
- **Finding ID:** `DISC-002`
- **Title:** `erase_member_profile` diverges from `05_PROFILE_LIFECYCLE.md` (leaves membership ACTIVE & linked, non-idempotent) and blocks `VIEWER` self-erasure
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/privacy_service.py`, `app/api/people.py`
- **Exact file and line references:** `app/services/privacy_service.py:23-72`; `app/api/people.py:155-176`
- **Relevant architectural decisions:** `ADR-0004` (`OD-05`), `docs/discovery/member-profile/05_PROFILE_LIFECYCLE.md:115, 120`, `DEC-003`
- **Preconditions:** Linked `VIEWER` or `MEMBER` (or `GUEST`) calling `POST /people/<self>/erase`.
- **Reproduction steps:** (1) `VIEWER` calls `POST /people/<self>/erase` -> `403`; (2) `MEMBER` calls twice -> 2nd returns `400`; (3) inspect `profile.membership_id`, `profile.expires_at`, and `SpaceMembership.status` -> all left intact.
- **Expected behavior:** `VIEWER` can self-erase; repeat call is idempotent `200 OK`; `membership_id` unlinked, `expires_at` cleared, and membership revoked per `DEC-003`.
- **Observed behavior:** `api/people.py:159` requires `space:write`; `privacy_service.py:46-57` raises `ValueError` on repeat and leaves `membership_id`, `expires_at`, and `SpaceMembership.status` unchanged (also enabling `BUG-001`).
- **User impact:** `VIEWER`s cannot exercise self-erasure; erased guests retain active access.
- **Security or data integrity implications:** GDPR/privacy and authorization bypass (`P1`).
- **Root cause:** Route capability mismatch and incomplete lifecycle cleanup in `erase_member_profile`.
- **Proposed remediation:** Implement `STAB-204` per `DEC-003`.
- **Acceptance criteria:** `VIEWER` self-erase returns `200`; repeat returns `200`; `membership_id` & `expires_at` cleared; membership handled per `DEC-003`.
- **Required regression tests:** `tests/test_stabilization_identity_lifecycle.py`.
- **Migration implications:** None.
- **Dependencies:** `DEC-003`, `BUG-001`
- **Implementation status:** `OPEN`

### DISC-003 — Unexpired `GUEST` can mint permanent Spaces as `OWNER`; non-deterministic Space role lookup
- **Finding ID:** `DISC-003`
- **Title:** Unexpired `GUEST` with `MEMBER` role can create unlimited permanent Spaces as `OWNER`; `POST /api/spaces` role check is non-deterministic for multi-Space users
- **Severity:** `P2`
- **Verification status:** `REQUIRES PRODUCT DECISION` (Static verified; awaiting `DEC-002`)
- **Affected components:** `app/api/spaces.py`, `app/core/auth.py`
- **Exact file and line references:** `app/api/spaces.py:122-160`; `app/core/auth.py:53-59`
- **Relevant architectural decisions:** `ADR-0004` (`OD-01`), `DEC-002`
- **Preconditions:** Unexpired `GUEST` with `MEMBER` role, OR multi-Space user who is `VIEWER` in Space A and `OWNER` in Space B calling `POST /api/spaces` without `?space_id`.
- **Reproduction steps:** Call `POST /api/spaces` with `{"name": "Guest Space"}`.
- **Expected behavior:** Temporary `GUEST`s cannot mint permanent Spaces (`DEC-002`); multi-Space eligibility is deterministic.
- **Observed behavior:** Active `GUEST` receives `201` + permanent `OWNER`/`RESIDENT`; `_resolve_membership_for_account` has no `ORDER BY` so multi-Space users non-deterministically get `201` or `403`.
- **User impact:** Unintended Space creation by temporary visitors and flaky `403` for legitimate multi-Space owners.
- **Security or data integrity implications:** Platform privilege escalation (`P2`).
- **Root cause:** Platform endpoint checks an arbitrary single Space membership's `space:write` capability.
- **Proposed remediation:** Implement `STAB-102` per `DEC-002`.
- **Acceptance criteria:** `GUEST` receives `403`; multi-Space `RESIDENT` with `>=1` `OWNER`/`MEMBER` membership deterministically receives `201`.
- **Required regression tests:** `tests/test_stabilization_authz_matrix.py`.
- **Migration implications:** None.
- **Dependencies:** `DEC-002`, `BUG-002`
- **Implementation status:** `OPEN`

### DISC-004 — Food and recipe mutations omit `Item.domain == "FOOD"` guard
- **Finding ID:** `DISC-004`
- **Title:** Food consumption, waste, open, precision, and recipe matching omit `Item.domain == "FOOD"` filter, allowing mutation of `ASSET`/`CONSUMABLE` items even when `inventory` is disabled
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/food_service.py`, `app/services/recipes/matching.py`
- **Exact file and line references:** `app/services/food_service.py:477-484, 496-515, 687-691, 767-771, 814-818`; `app/services/recipes/matching.py:49-59`
- **Relevant architectural decisions:** `ADR-0003` (`D2`), `.antigravity/rules.md` (rule 8)
- **Preconditions:** Space has an `ASSET` or `CONSUMABLE` `Item` (even with `inventory` module disabled).
- **Reproduction steps:** Call `POST /api/spaces/<id>/food/consume` or `/food/items/<asset_id>/waste` with an `ASSET`'s `item_id`.
- **Expected behavior:** Food endpoints operate strictly on `Item.domain == "FOOD"` and return `404`/`400` for non-food items.
- **Observed behavior:** Queries filter only `space_id` and `id`/`name`, consuming or disposing general `ASSET`/`CONSUMABLE` items.
- **User impact:** Accidental destruction/consumption of non-food household assets via food/recipe flows.
- **Security or data integrity implications:** Cross-module boundary bypass and data corruption (`P1`).
- **Root cause:** Missing `Item.domain == "FOOD"` predicate in 6 queries.
- **Proposed remediation:** Add `Item.domain == "FOOD"` to all 6 queries (`STAB-402`).
- **Acceptance criteria:** Non-food `item_id` passed to any food/recipe mutation returns `404`/`400` and leaves asset untouched.
- **Required regression tests:** `tests/test_epic4_food_lifecycle.py`, `tests/test_module_registry.py`.
- **Migration implications:** None.
- **Dependencies:** None.
- **Implementation status:** `OPEN`

### DISC-005 — Silent incompatible-unit arithmetic and `Decimal("0.00")` falsy fallback
- **Finding ID:** `DISC-005`
- **Title:** Incompatible units silently add/deduct raw quantities (`1 kg + 500 ml = 501 kg`), and `0.00` rounding triggers falsy fallback (`4 g -> 4.00 kg`)
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/inventory_service.py`, `app/services/tasks/executions.py`, `app/services/unit_service.py`, `app/services/recipes/meal_plan.py`
- **Exact file and line references:** `app/services/inventory_service.py:402-404`; `app/services/tasks/executions.py:179-183`; `app/services/unit_service.py:80-81`; `app/services/recipes/meal_plan.py:188`
- **Relevant architectural decisions:** Data integrity invariants
- **Preconditions:** Stock receipt, task deduction, or meal-plan shopping with incompatible units (e.g., `ml` vs `kg`) or small quantities (`4 g` converted to `kg`).
- **Reproduction steps:** (1) Receive `500 ml` into a `1 kg` item -> becomes `501.00 kg`; (2) convert `4 g` to `kg` in `shop_missing` -> `convert_quantity` returns `Decimal("0.00")` (falsy) -> `or net_missing` adds `4.00 kg`!
- **Expected behavior:** Incompatible units fail with explicit validation error (`400`); small conversions preserve precision or avoid falsy `or` fallback.
- **Observed behavior:** Silent factor-of-1000 unit corruption in inventory and shopping lists.
- **User impact:** Wildly inaccurate inventory quantities and shopping lists.
- **Security or data integrity implications:** Quantitative data corruption (`P1`).
- **Root cause:** Fallback `converted if converted is not None else raw_added` on incompatible units and truthiness check (`or`) on `Decimal("0.00")`.
- **Proposed remediation:** Reject incompatible units with `400` (`STAB-404`); replace `or net_missing` with `is not None` and preserve minimum precision in `unit_service.py`.
- **Acceptance criteria:** Incompatible unit receipt/deduction returns `400`; `4 g` vs `kg` never produces `4.00 kg`.
- **Required regression tests:** `tests/test_data_integrity.py`, `tests/test_epic5_recipes_meals.py`.
- **Migration implications:** None.
- **Dependencies:** `BUG-007`
- **Implementation status:** `OPEN`

### DISC-006 — Module enforcement gaps (`procurement/receive`, `containers`, `media`, `tasks`)
- **Finding ID:** `DISC-006`
- **Title:** Inconsistent module gating allows writing into disabled `inventory`/`food` modules and breaks `food`-only container management
- **Severity:** `P1`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/procurement_service.py`, `app/api/containers.py`, `app/api/media.py`, `app/services/tasks/executions.py`
- **Exact file and line references:** `app/services/procurement_service.py:750-819` vs `:689-690`; `app/api/containers.py:115, 177, 264, 352`; `app/api/media.py:49-177`; `app/services/tasks/executions.py:126-128`
- **Relevant architectural decisions:** `ADR-0003` (`D2`), `ADR-0004` (`OD-22`)
- **Preconditions:** Space has `inventory` or `food` disabled while `procurement`, `tasks`, or `media` is used.
- **Reproduction steps:** (1) Disable `inventory` and call `POST /procurement/<id>/receive` -> creates `Item` in disabled module; (2) enable `food` and disable `inventory` -> `POST/PATCH /containers` returns `403 MODULE_DISABLED` while `GET /containers` and `/food/bootstrap-locations` succeed; (3) upload media to `recipe_id` when `food` is disabled -> succeeds.
- **Expected behavior:** Consistent module gating per `ADR-0003` D2 across all endpoints and cross-module writes (`OD-22`).
- **Observed behavior:** `receive_procurement_item` omits module check; `containers` mutating routes exclude `food`-only Spaces; `media` omits target-entity module checks; `tasks` generic deduction hardcodes `"food"` even for `CONSUMABLE` templates.
- **User impact:** Module toggles behave inconsistently or fail to isolate disabled modules.
- **Security or data integrity implications:** Module boundary violation (`P1`).
- **Root cause:** Ad-hoc per-route checks instead of consistent target-domain module gating.
- **Proposed remediation:** Align module checks across all 4 components (`STAB-504`).
- **Acceptance criteria:** Disabled modules reject cross-module writes (`OD-22`); `food`-only Spaces manage kitchen containers cleanly.
- **Required regression tests:** `tests/test_module_registry.py`.
- **Migration implications:** None.
- **Dependencies:** None.
- **Implementation status:** `OPEN`

### DISC-007 — `RRULE` aware-validation vs naive-execution timezone crash
- **Finding ID:** `DISC-007`
- **Title:** Valid RFC 5545 `RRULE` with `UNTIL=...Z` passes creation and crashes with 500 `ValueError` on task completion/skip
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/tasks/common.py`, `app/services/tasks/chaining.py`
- **Exact file and line references:** `app/services/tasks/common.py:123`; `app/services/tasks/chaining.py:179`
- **Relevant architectural decisions:** None
- **Preconditions:** TaskDefinition created with `RRULE:FREQ=DAILY;UNTIL=20270101T000000Z`.
- **Reproduction steps:** Create recurring task with `UNTIL=...Z`, then complete or skip an instance.
- **Expected behavior:** Next recurrence computes cleanly in UTC without error.
- **Observed behavior:** Validation passes timezone-aware `dtstart`, whereas execution passes `anchor.replace(tzinfo=None)` (naive), raising `ValueError: RRULE UNTIL values must be specified in UTC when DTSTART is timezone-aware` (inverse mismatch -> 500).
- **User impact:** Completing or skipping recurring tasks with an end date permanently fails with HTTP 500.
- **Security or data integrity implications:** Functional reliability defect (`P2`).
- **Root cause:** Timezone-aware vs naive `dtstart` mismatch between validation and recurrence execution.
- **Proposed remediation:** Use UTC-aware `dtstart` consistently in both `common.py` and `chaining.py` (normalizing naive `UNTIL` if needed) (`STAB-305`).
- **Acceptance criteria:** Tasks with `UNTIL=...Z` and naive `UNTIL=...` both create, complete, and skip cleanly.
- **Required regression tests:** `tests/test_task_system.py`.
- **Migration implications:** None.
- **Dependencies:** None.
- **Implementation status:** `OPEN`

### DISC-008 — Missing global HTTP security headers, JSON 500 handler, `main.py` startup order, SPA prefix guard
- **Finding ID:** `DISC-008`
- **Title:** Missing global HTTP security headers and JSON error handlers; `main.py` sets `PRP_AUTH_MODE` after `create_app()`; SPA path check lacks `commonpath`
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/__init__.py`, `main.py`, `deploy/Caddyfile.example`
- **Exact file and line references:** `app/__init__.py:40-42, 78-83, 197-203`; `main.py:9, 18-22`; `deploy/Caddyfile.example`
- **Relevant architectural decisions:** Security hardening baseline
- **Preconditions:** Standard API/SPA responses or unhandled 500 error.
- **Reproduction steps:** Inspect response headers on `/api/spaces` and `/`; trigger an unhandled 500 -> returns HTML instead of JSON.
- **Expected behavior:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` set globally; API 404/405/500 return JSON; `main.py` sets dev env before `create_app()`; SPA uses `os.path.commonpath`.
- **Observed behavior:** No global security headers; unhandled 500 returns Werkzeug HTML dumped into frontend toasts; `create_app()` runs before `main.py:19`.
- **User impact:** Reduced browser defense-in-depth and broken error toasts on 500s.
- **Security or data integrity implications:** Defense-in-depth hardening gap (`P2`).
- **Root cause:** Only `413` error handler and media-route headers were registered.
- **Proposed remediation:** Implement `STAB-505`.
- **Acceptance criteria:** Security headers present on all responses; `/api/*` 500 returns JSON `{"error": "Internal server error"}`.
- **Required regression tests:** `tests/test_hardening_security.py`.
- **Migration implications:** None.
- **Dependencies:** None.
- **Implementation status:** `OPEN`

### DISC-009 — Explicit `null` on `PATCH` causes unhandled 500s across domain endpoints
- **Finding ID:** `DISC-009`
- **Title:** Explicit JSON `null` for non-nullable fields in `PATCH` requests causes unhandled 500 `InvalidOperation`/`TypeError`/`IntegrityError`
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/inventory_service.py`, `app/services/recipes/crud.py`, `app/services/tasks/definitions.py`, `app/services/recipes/meal_plan.py`, `app/api/recipes.py`
- **Exact file and line references:** `inventory_service.py:295-325`; `recipes/crud.py:420-443`; `tasks/definitions.py:226-243`; `recipes/meal_plan.py:774-779`; `api/recipes.py:416-423`
- **Relevant architectural decisions:** None
- **Preconditions:** Authenticated `MEMBER` sending `PATCH` with `{"quantity": null}`, `{"title": null}`, `{"planned_date": null}`, etc.
- **Reproduction steps:** Send `PATCH /api/spaces/<id>/items/<id>` with `{"quantity": null}` -> `Decimal("None")` -> 500.
- **Expected behavior:** Controlled `400 Bad Request` validation error.
- **Observed behavior:** Unhandled 500 exceptions; `POST /meal-plan/shop-missing` also lacks `session.rollback()` on error.
- **User impact:** Server errors on malformed client updates.
- **Security or data integrity implications:** Input validation / stability defect (`P2`).
- **Root cause:** Update handlers check `"field" in model_fields_set` without rejecting `None` for non-nullable DB columns.
- **Proposed remediation:** Validate non-null constraints in Pydantic update schemas / services and add `try/except` rollback in `api/recipes.py` (`STAB-505`).
- **Acceptance criteria:** Explicit `null` on non-nullable fields returns `400` across items, recipes, tasks, and meal plans.
- **Required regression tests:** `tests/test_data_integrity.py`.
- **Migration implications:** None.
- **Dependencies:** None.
- **Implementation status:** `OPEN`

### DISC-010 — Editing `ARCHIVED` profiles allowed; `RESIDENT` accepts `expires_at`; `/export` returns raw status
- **Finding ID:** `DISC-010`
- **Title:** `update_member_profile` allows editing `ARCHIVED` profiles and setting `expires_at` on `RESIDENT` profiles; `/export` reports `"ACTIVE"` for expired guests
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/people_service.py`, `app/services/privacy_service.py`
- **Exact file and line references:** `app/services/people_service.py:191, 257-290`; `app/services/privacy_service.py:146`
- **Relevant architectural decisions:** `ADR-0004` (`OD-01`, `OD-21`)
- **Preconditions:** Archived profile, resident profile, or expired guest profile.
- **Reproduction steps:** (1) `PATCH /people/<archived_id>` with `{"eligible_for_rotation": true}` -> `200`; (2) create/update `RESIDENT` with `expires_at` -> accepted; (3) call `/people/<expired_guest>/export` -> `status: "ACTIVE"`.
- **Expected behavior:** `ARCHIVED` profiles reject edits until restored (`400`/`409`); `RESIDENT` rejects `expires_at` (`400`); `/export` returns `effective_profile_status(profile)`.
- **Observed behavior:** All three are permitted/misreported.
- **User impact:** Inconsistent profile lifecycle state and inaccurate GDPR data export.
- **Security or data integrity implications:** State machine inconsistency (`P2`).
- **Root cause:** Missing `ARCHIVED` guard, missing `RESIDENT` `expires_at` check, and raw column serialization.
- **Proposed remediation:** Implement `STAB-205`.
- **Acceptance criteria:** All three cases validated and tested.
- **Required regression tests:** `tests/test_stabilization_identity_lifecycle.py`.
- **Migration implications:** None.
- **Dependencies:** `WP-02`
- **Implementation status:** `OPEN`

### DISC-011 — `bootstrap_production_database`, dev fallback, and `get_actor_id` identity/status gaps
- **Finding ID:** `DISC-011`
- **Title:** `bootstrap_production_database` omits `identity_provider`/account-status checks; dev fallback skips `_enforce_account_status`; `get_actor_id` ignores `space_id` when cached
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/database.py`, `app/core/auth.py`
- **Exact file and line references:** `app/database.py:53, 134, 151-165`; `app/core/auth.py:283-288, 367-379`
- **Relevant architectural decisions:** `ADR-0004` (`D1`)
- **Preconditions:** Multi-provider DB during bootstrap, suspended dev account, or multi-Space `get_actor_id` call.
- **Reproduction steps:** Inspect `bootstrap_production_database` (`database.py:151-165`), dev fallback (`auth.py:283-288`), and `get_actor_id` (`auth.py:367-379`).
- **Expected behavior:** Bootstrap filters by configured `identity_provider` and verifies `UserAccount.status == "ACTIVE"`; dev fallback calls `_enforce_account_status`; `get_actor_id` verifies `g.current_user.space_id == space_id`.
- **Observed behavior:** Bootstrap ignores `identity_provider` and `UserAccount.status`, silently reactivates `REVOKED` memberships, and calls `Base.metadata.create_all`; dev fallback skips suspension check; `get_actor_id` returns cached membership without checking `space_id`.
- **User impact:** Latent cross-provider/suspension/cross-Space actor bugs.
- **Security or data integrity implications:** Defense-in-depth authorization/bootstrap risk (`P2`).
- **Root cause:** Missing guards in bootstrap and request-cache helpers.
- **Proposed remediation:** Implement `STAB-106`.
- **Acceptance criteria:** All 3 helpers enforce `identity_provider`, account status, and `space_id` checks.
- **Required regression tests:** `tests/test_authorization.py`.
- **Migration implications:** None.
- **Dependencies:** `WP-01`
- **Implementation status:** `OPEN`

### DISC-012 — Media storage/DB non-atomicity, cascade file orphans, and Windows `\` path leak
- **Finding ID:** `DISC-012`
- **Title:** Media upload/delete storage ops run outside DB commit ordering; recipe cascade deletes orphan files; `os.path.basename` leaks Windows paths on Linux
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/services/media_service.py`, `app/api/media.py`, `app/models/media.py`, `app/services/recipes/crud.py`
- **Exact file and line references:** `app/services/media_service.py:231-267, 248, 384-390`; `app/api/media.py:170`; `app/models/media.py:33-35`; `app/services/recipes/crud.py:482`
- **Relevant architectural decisions:** `ADR-0003` (`D3`)
- **Preconditions:** Failed DB commit on media upload/delete, deleting a recipe with attached photos, or uploading from Windows client to Linux server.
- **Reproduction steps:** Delete a recipe with media -> DB rows cascade-deleted while `.webp` files remain forever; pass `filename="C:\\Users\\Alice\\img.jpg"` on Linux -> `os.path.basename` preserves full Windows path.
- **Expected behavior:** Storage cleanup on upload rollback; DB commit before storage deletion; recipe delete removes attached storage files; basename strips both `/` and `\`.
- **Observed behavior:** Orphaned files on rollback/recipe-delete, dangling DB rows if delete commit fails, and Windows username leaked into DB.
- **User impact:** Unbounded disk bloat and client path leakage.
- **Security or data integrity implications:** Storage integrity and minor PII path leak (`P2`).
- **Root cause:** Storage mutations executed before DB commit and OS-dependent `os.path.basename`.
- **Proposed remediation:** Implement `STAB-405`.
- **Acceptance criteria:** Upload rollback cleans files; delete & recipe delete commit DB before deleting files; Windows paths stripped cleanly.
- **Required regression tests:** `tests/test_epic_ux2_mobile_media_quests.py`, `tests/test_epic5_recipes_meals.py`.
- **Migration implications:** None.
- **Dependencies:** `WP-04`
- **Implementation status:** `OPEN`

### DISC-013 — Naive `DateTime` columns, `date.today()` mismatches, and missing DB-level constraints
- **Finding ID:** `DISC-013`
- **Title:** Naive `DateTime` columns (`Event.timestamp`, `Space`, `Container`, `Item`), server-local `date.today()`, missing composite Space-scoped FKs on 6 creator & domain tables, and missing `containers` self-parent DB check
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/models/events.py`, `app/models/identity.py`, `app/models/inventory.py`, `app/models/food.py`, `app/models/procurement.py`, `app/models/media.py`, `app/models/tasks.py`, `app/services/food_service.py`, `app/services/lifecycle_service.py`, `app/services/recipes/*`
- **Exact file and line references:** `models/events.py:24`; `models/identity.py:39, 144`; `models/inventory.py:35, 42-43, 96-97`; `services/food_service.py:288, 430-436, 776, 833`; `services/lifecycle_service.py:98`; `services/recipes/matching.py:119`; `services/recipes/meal_plan.py:458, 613`; `015_drop_legacy_users.py:22-29`
- **Relevant architectural decisions:** `.antigravity/rules.md` (rule 1)
- **Preconditions:** PostgreSQL server in non-UTC timezone or direct DB mutation bypassing app layer.
- **Reproduction steps:** Compare `Event.timestamp` (naive `DateTime`) with UTC-aware query parameters in `food_service.py:430-436` and `api/events.py:133-143`.
- **Expected behavior:** Consistent UTC-aware timestamps (`datetime.now(timezone.utc).date()`), DB `ck_containers_no_self_parent`, and composite Space-scoped FKs where safe.
- **Observed behavior:** Mixed naive/aware columns, server-local `date.today()`, missing `parent_id <> id` check, and single-column creator/domain FKs.
- **User impact:** Potential timezone-offset date skew and weaker DB defense-in-depth.
- **Security or data integrity implications:** Schema integrity & timezone consistency (`P2`).
- **Root cause:** Early `001`–`009` migrations predated `DateTime(timezone=True)` and composite Space-scoped FK conventions.
- **Proposed remediation:** Standardize UTC date helpers (`STAB-405`), add `ck_containers_no_self_parent` and `(space_id, original_profile_id)` FK in additive `016`, and evaluate safe `TIMESTAMPTZ` / composite FK additions in `WP-07`.
- **Acceptance criteria:** Zero `date.today()` in domain services; DB prevents self-parent containers; `alembic check` passes with zero drift.
- **Required regression tests:** `tests/test_data_integrity.py`, `tests/test_authorization.py::test_alembic_check_zero_model_drift`.
- **Migration implications:** Additive constraints in `016` (verify zero existing violations before applying).
- **Dependencies:** `WP-04`, `WP-07`
- **Implementation status:** `OPEN`

### DISC-014 — Unencoded `${spaceId}` URL interpolation, `HAImportModal` token retention, and `App.tsx` toast/balance bugs
- **Finding ID:** `DISC-014`
- **Title:** 9 frontend API modules interpolate `${spaceId}` without `encodeURIComponent`; `HAImportModal` retains sensitive `haToken` across close/Space switch; optimistic Space-switch toast & wrong `currentUserBalance` fallback
- **Severity:** `P2`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `frontend/src/api/{containers,food,lifecycle,media,procurement,quests,recipes,tasks,templates}.ts`, `frontend/src/components/HAImportModal.tsx`, `frontend/src/App.tsx`, `frontend/src/components/SpaceSwitcher.tsx`
- **Exact file and line references:** `HAImportModal.tsx:18-24`; `App.tsx:109, 444-460, 660-669`; `SpaceSwitcher.tsx:58-64`
- **Relevant architectural decisions:** None
- **Preconditions:** Entering non-UUID `space_id` or closing `HAImportModal` and switching Spaces.
- **Reproduction steps:** (1) Enter `haToken` in Space A -> close modal -> switch to Space B -> reopen `HAImportModal` -> Space A's token and result remain in form state; (2) enter invalid `space_id` in `SpaceSwitcher` -> green `"Space switched"` toast fires before auth check.
- **Expected behavior:** All path segments `encodeURIComponent`-encoded and UUID-validated; `HAImportModal` clears `haToken`/`haUrl`/`result`/`error` on close or `spaceId` change; toast fires only after verified load; `currentUserBalance` never shows another member's balance.
- **Observed behavior:** Token persists across Spaces; unencoded path interpolation; premature success toast; single-member balance fallback can display another person's balance.
- **User impact:** Accidental credential submission across Spaces and misleading UI state.
- **Security or data integrity implications:** Client-side credential hygiene and URL path integrity (`P2`).
- **Root cause:** Missing `useEffect` reset on `isOpen`/`spaceId` and missing URL encoding.
- **Proposed remediation:** Implement `STAB-604`.
- **Acceptance criteria:** `HAImportModal` resets completely on close/`spaceId` change; all API modules encode path params; Space switch validates before toast.
- **Required regression tests:** Frontend Vitest tests (`WP-06`).
- **Migration implications:** None.
- **Dependencies:** `WP-06`
- **Implementation status:** `OPEN`

### DISC-015 — Operational, performance, and documentation drift bundle
- **Finding ID:** `DISC-015`
- **Title:** `GET /tasks/instances` DB commit side-effect; unbounded `/events` in-memory scan; N+1 queries; duplicate `SPACE_MEMBERSHIP_REVOKED` event on already-revoked accounts; stale governance docs
- **Severity:** `P3`
- **Verification status:** `CONFIRMED` (Static verified)
- **Affected components:** `app/api/tasks/executions.py`, `app/api/events.py`, `app/api/tasks/common.py`, `app/services/privacy_service.py`, `.antigravity/rules.md`, `README.md`, `docs/discovery/member-profile/*`, `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md`
- **Exact file and line references:** `app/api/tasks/executions.py:69-71, 456`; `app/api/events.py:182-206`; `app/api/tasks/common.py:336-353`; `app/services/privacy_service.py:245-290`; `.antigravity/rules.md:4,7,8`; `README.md:7,104`
- **Relevant architectural decisions:** `ADR-0003`, `ADR-0004`
- **Preconditions:** Growing event history, read-only `VIEWER` calling `GET /tasks/instances`, or account deletion with already-revoked memberships.
- **Reproduction steps:** Inspect references above.
- **Expected behavior:** Bounded DB-side event filtering, no duplicate revocation events for already-`REVOKED` memberships, eliminated N+1 queries, and synchronized docs.
- **Observed behavior:** `GET /events?container_id=...` loads all Space events into Python memory; `delete_user_account` emits `SPACE_MEMBERSHIP_REVOKED` even for already-`REVOKED` rows; docs still cite legacy `User` and `198` tests.
- **User impact:** Degraded performance at scale and noisy/stale operational documentation.
- **Security or data integrity implications:** Minor DoS/noise risk (`P3`).
- **Root cause:** Incremental MVP/People Foundations changes without final doc/query sweep.
- **Proposed remediation:** Resolve in `WP-07` (`STAB-704`) and `WP-03` (`STAB-306`).
- **Acceptance criteria:** No duplicate revocation events; bounded event queries; docs reflect post-stabilization state.
- **Required regression tests:** `tests/test_activity_feed_scopes.py`, `tests/test_membership_lifecycle_inc3.py`.
- **Migration implications:** None.
- **Dependencies:** `WP-07`
- **Implementation status:** `OPEN`
