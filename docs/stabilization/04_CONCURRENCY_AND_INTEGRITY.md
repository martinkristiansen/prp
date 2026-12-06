# PRP Platform Integrity Release — Concurrency, Locking & Data Integrity Policy

**Epic:** `STAB-01`  
**Status:** WP-00 Design Baseline  
**Related Findings:** `BUG-006`, `BUG-007`, `BUG-008`, `BUG-015`, `RISK-001`, `DISC-004`, `DISC-005`, `DISC-012`, `DISC-013`  
**Related Governance:** `ADR-0004` (`OD-16`, `OD-19`)

---

## 1. Deterministic Lock Ordering Policy (Deadlock Prevention)

All multi-entity write transactions on PostgreSQL MUST acquire `SELECT ... FOR UPDATE` locks in the following strict global hierarchy (ascending UUID order within any single table):

```
1. UserAccount          (ordered by user_accounts.id ASC)
2. Space                (ordered by spaces.id ASC)
3. SpaceMembership      (ordered by space_memberships.id ASC)
4. MemberProfile        (ordered by member_profiles.id ASC)
5. Domain Aggregates    (ordered by table, then id ASC):
   a. Container
   b. Item
   c. ProcurementItem
   d. TaskDefinition -> TaskInstance
   e. MealPlanEntry / Recipe
```

**Rules:**
- Never read mutable authorization/state fields *before* acquiring the required lock and then act on stale ORM attributes (`delete_user_account` currently violates this at `app/services/privacy_service.py:203-217`). Always lock first, then load/re-read (`populate_existing=True` or `session.refresh(...)`).
- Never hold locks across external network calls (e.g., Home Assistant HTTP requests).
- Prefer **atomic conditional `UPDATE ... WHERE <expected_state>`** combined with `rowcount == 1` verification for terminal state transitions (tasks, procurement receipt, meal cooking, food waste).

---

## 2. Operation-Specific Concurrency & Transaction Contracts

### 2.1 Identity & Membership Lifecycle (`WP-01`, `WP-02`)
| Operation | Current Defect | Target Locking & Transaction Contract |
|---|---|---|
| `delete_user_account` (`privacy_service.py:182-307`) | Does not lock `UserAccount`; loads `memberships` **before** acquiring `Space` `FOR UPDATE` (TOCTOU can bypass sole-OWNER check or miss newly granted Space). | Lock `UserAccount` `FOR UPDATE` first -> load all `SpaceMembership`s -> lock distinct `Space` rows ordered by `Space.id ASC` `FOR UPDATE` -> re-query `SpaceMembership`s & linked `MemberProfile`s under lock -> verify effective last-OWNER invariant -> revoke/erase atomically. |
| `set_user_account_status` (`identity_service.py:193-217`) | Zero locks; zero sole-OWNER check when suspending. | Lock `UserAccount` `FOR UPDATE` -> lock owned `Space` rows ordered by `id ASC` -> verify suspending does not leave any Space with `0` effective OWNERs. |
| `grant_space_membership` / `change_membership_role` / `revoke_space_membership` (`membership_service.py`) | Cross-Space `UserAccount` creation races on `uq_user_accounts_provider_subject` (500 `IntegrityError`); `_count_active_owners` ignores `UserAccount.status` and guest expiry. | Lock `Space` `FOR UPDATE` (and `UserAccount` if existing; catch/retry `IntegrityError` via savepoint on concurrent account creation) -> lock target `SpaceMembership` & `MemberProfile` -> enforce effective last-OWNER invariant. |
| `link` / `unlink` / `archive` / `restore` / `update` / `erase` `MemberProfile` (`people_service.py`, `privacy_service.py`) | Zero `FOR UPDATE` locks; races with `revoke`, `delete_user_account`, `redeem_rewards`, task assignment; unhandled 500 `IntegrityError` on concurrent link. | Lock `SpaceMembership` (if involved) then `MemberProfile` `FOR UPDATE` -> re-check state & `OD-18` provenance under lock -> run synchronous `ProfileLifecycleHook`s in same transaction -> map `IntegrityError` to `409 Conflict`. |

### 2.2 Task Execution & Reward Accounting (`WP-03`, `WP-04`)
| Operation | Current Defect | Target Locking & Transaction Contract |
|---|---|---|
| `complete_task_instance` / `skip_task_instance` (`tasks/executions.py:308-320, 523-535`) | Uses conditional `UPDATE ... WHERE status NOT IN ('DONE','SKIPPED')` (good), but races with unlocked `snooze`/`claim`/`promote`. | Keep atomic conditional `UPDATE` + lock target `MemberProfile` `FOR UPDATE` (or re-verify `ACTIVE` under lock) when crediting rewards. |
| `snooze_task_instance` (`tasks/executions.py:451-475`) | **P0 Task Resurrection:** Plain ORM `instance.status = "SNOOZED"` can overwrite concurrent `DONE`/`SKIPPED`, enabling double rewards. | Replace with atomic conditional `UPDATE task_instances SET status='SNOOZED', due_at=... WHERE id=... AND space_id=... AND status NOT IN ('DONE','SKIPPED')` and verify `rowcount == 1`. |
| `claim_task_instance` (`tasks/executions.py:578-611`) | **P0 Task Resurrection:** Plain ORM write can overwrite concurrent `DONE`/`SKIPPED` back to `OPEN`. | Lock `MemberProfile` (if needed) and execute atomic conditional `UPDATE task_instances ... WHERE id=... AND space_id=... AND status NOT IN ('DONE','SKIPPED')` with `rowcount == 1`. |
| `promote_due_scheduled_instances` (`tasks/chaining.py:118-155`) | **P0 Task Resurrection:** Plain ORM `inst.status = "OPEN"` during `GET /tasks/instances` can overwrite concurrent `DONE`/`SKIPPED`. | Replace with bulk conditional `UPDATE task_instances SET status='OPEN' WHERE space_id=... AND status='SCHEDULED' AND due_at <= ...` (and evaluate removing DB mutation from `GET` in `WP-07`). |
| `redeem_rewards` (`tasks/executions.py:674-727`) | Validates profile status & `is_self`/`is_passive` **before** `FOR UPDATE`; never re-validates under lock; service fails open if `actor_role_name=""`. | Acquire `MemberProfile` `FOR UPDATE` FIRST -> re-validate `ACTIVE` + `OD-02` role/ownership (fail-closed) -> sum `RewardLedger` -> verify `balance >= points` -> insert debit row. |

### 2.3 Resource Consumption & Procurement Receipt (`WP-04`)
| Operation | Current Defect | Target Locking & Transaction Contract |
|---|---|---|
| `consume_food` (`food_service.py:463-616`) | Unlocked `select(Item)` + Python subtraction; lost updates & over-consumption; missing `Item.domain == "FOOD"` filter (`DISC-004`). | Filter `Item.domain == "FOOD"`; lock candidate `Item` rows `FOR UPDATE` in deterministic order (`id ASC` after FEFO selection or lock candidate set by `id ASC` then sort in memory); compute actual deducted quantity strictly from locked `quantity`; reject/cap without lost updates; emit events matching exact persisted delta. |
| `register_food_waste` (`food_service.py:678-757`) | Unlocked `select(Item)`; no guard against already `DISPOSED`/`CONSUMED`; missing `Item.domain == "FOOD"`. | Lock `Item` `FOR UPDATE`; verify `domain == "FOOD"` and `status not in ("DISPOSED", "CONSUMED")`; update atomically. |
| `receive_stock_into_item` / `update_item` (`inventory_service.py:243-449`) | Unlocked Python `old_qty + delta`; silent incompatible-unit addition (`DISC-005`). | Lock `Item` `FOR UPDATE` (or SQL `Item.quantity + delta`); reject incompatible units with `400` instead of silent raw-number addition. |
| `_deduct_consumable_resources` (`tasks/executions.py:101-227`) | Unlocked `select(Item)`; silent incompatible-unit deduction; inaccurate `"deducted"` event value when clamped. | Lock target `Item`s ordered by `id ASC` `FOR UPDATE`; validate unit compatibility; emit actual deducted amount; handle `STORED`/`RESERVED` -> `CONSUMED`. |
| `cook_recipe` (`recipes/meal_plan.py:347-509`) | Unlocked `consume_food`, Python `times_cooked + 1`, no check/atomic transition on `MealPlanEntry.status == "COOKED"`. | Atomically claim `MealPlanEntry` via `UPDATE ... WHERE status != 'COOKED'` (`rowcount == 1`); increment `Recipe.times_cooked` via SQL `Recipe.times_cooked + 1`; lock food items in deterministic order. |
| `receive_procurement_item` & `complete_shopping_trip` (`procurement_service.py:606-819`) | Unlocked `select(ProcurementItem)` -> duplicate `Item` lots & duplicate `ShoppingTrip` rows; `PATCH` (`:420-421`) allows rewinding `RECEIVED` -> `PURCHASED`. | Atomic conditional `UPDATE procurement_items SET status='RECEIVED' WHERE id=... AND space_id=... AND status NOT IN ('RECEIVED','CANCELLED')` (`rowcount == 1`) before calling `_receive_row_into_inventory`; forbid `PATCH` transitions out of terminal `RECEIVED` (and `CANCELLED`). |

### 2.4 Hierarchy Cycles & Media Atomicity (`WP-04`)
- **Container & Task DAG cycles (`api/containers.py:381-393`, `tasks/chaining.py:15-96`):** Acquire `Space` `FOR UPDATE` before running cycle-detection DFS and inserting/updating parent/edge so concurrent `A->B` and `B->A` cannot commit a cycle.
- **Media storage atomicity (`media_service.py:231-267, 384-390`, `recipes/crud.py:482`):** On upload, delete written storage files in `except` rollback handler; on delete (and recipe cascade delete), collect storage keys, commit DB deletion first, then delete files from storage (best-effort with logged warning on orphan rather than dangling DB row pointing to deleted file).

---

## 3. Database-Level Constraints & Invariants

| Invariant | Current State | Stabilization Target |
|---|---|---|
| `events` & `reward_ledger` immutability | PG `BEFORE UPDATE/DELETE/TRUNCATE` + SQLite `BEFORE UPDATE/DELETE` triggers | Preserve unconditionally; verify enforcement via negative DML in `verify_restore.sh` (`WP-07`). |
| `items.quantity >= 0` | `ck_items_quantity_non_negative` | Preserve; enforce locked accurate deltas so inventory and events never diverge. |
| `containers.parent_id <> id` | App-only check (`DISC-013`) | Add DB `CheckConstraint("parent_id IS NULL OR parent_id <> id")` in additive migration. |
| `space_memberships.original_profile_id` uniqueness & FK | Nullable UUID, no FK, no unique index (`BUG-004`, `DISC-013`) | Add partial unique index `uq_space_memberships_space_original_profile (space_id, original_profile_id) WHERE original_profile_id IS NOT NULL` + composite FK `(space_id, original_profile_id) -> member_profiles(space_id, id)` (pending `DEC-004`). |
| `space_memberships.access_expires_at` | Not present (`BUG-001`) | Additive nullable `DateTime(timezone=True)` column on `space_memberships` (pending `DEC-001`). |
| Timezone-aware timestamps (`DISC-013`) | `Event.timestamp`, `Space.created_at`, `Container`/`Item` timestamps are naive `DateTime` | Standardize on UTC-aware datetimes in application writes and evaluate safe additive `TIMESTAMPTZ` migration in `WP-07`. |

---

## 4. PostgreSQL vs. SQLite Concurrency Testing Policy

- **SQLite is insufficient** for concurrency proof because SQLite ignores `SELECT ... FOR UPDATE` and serializes whole-database writes.
- Every concurrency defect (`BUG-006`, `BUG-007`, `BUG-008`, `RISK-001`) MUST have a multi-connection PostgreSQL 16 test in `tests/test_concurrency_pg.py` using:
  - Independent SQLAlchemy `Session` / `Connection` instances from a pooled PG16 engine,
  - `threading.Barrier` to synchronize simultaneous entry into the critical section,
  - Assertions on both **final DB state** (quantities, statuses, balances, owner counts) and **immutable ledger/event counts** (no duplicate events or double rewards).
- Because this Windows host has no local PostgreSQL 16 or Docker installation, PG16 concurrency tests must execute and pass in GitHub Actions PostgreSQL 16 CI (or a provisioned PG16 instance) before GATE C sign-off.
