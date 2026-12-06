# 01 — Existing Identity Dependencies Inventory

- **Document status:** Discovery Deliverable (Revised after Track A Platform Hardening)
- **Original Audit Baseline:** Post-Technical Modularization Phases 1–5 (`bfeac6f`), Alembic revision `010_space_modules`, `ADR-0003`
- **Current Baseline:** Post-Track A Platform Hardening (working tree on top of `bfeac6f`, still Alembic revision `010_space_modules`; zero identity schema changes). See [10_PLATFORM_HARDENING_REPORT.md](./10_PLATFORM_HARDENING_REPORT.md) for all implemented existing-platform fixes.
- **Scope:** Exhaustive inventory of all identity, authentication, membership, actor, assignee, beneficiary, and historical user references across backend models, Alembic migrations (`001`–`010`), `app/database.py`, `app/core/`, `app/schemas/`, `app/api/`, `app/services/`, `frontend/src/`, `scripts/`, and `tests/`.

> **Epistemic Tagging Legend (used across this discovery package):**
> - **[Verified Finding]** — Directly observed in repository source files (with exact file path and line numbers).
> - **[Assumption]** — Explicit working assumption made where runtime/deployment state is outside the repository.
> - **[Proposal]** — Proposed target design or remediation (not yet implemented).
> - **[Open Decision]** — Unresolved product/architecture choice requiring Product Owner sign-off (tracked in [09_OPEN_DECISIONS_AND_RISKS.md](./09_OPEN_DECISIONS_AND_RISKS.md)).

---

## 1. Executive Summary

**[Verified Finding]** Today, the single `users` table (`app/models/identity.py:37-50`) is Space-scoped (`SpaceScopedMixin`) and collapses **five distinct semantic responsibilities** into one row:

1. **Authentication identity** (`subject_id`, `email`) — duplicated per Space whenever one human belongs to multiple Spaces.
2. **Authorization membership** (`space_id`, `role_id -> roles.id`) — binding an authenticated user to `OWNER`, `MEMBER`, or `VIEWER`.
3. **Authenticated mutation actor** (`Event.actor_id`, `*.created_by`, `ShoppingTrip.completed_by`, `MediaAttachment.uploaded_by`).
4. **Domain participant / Task assignee** (`TaskDefinition.default_assignee_id`, `TaskDefinition.last_assigned_member_id`, `TaskInstance.assigned_to`).
5. **Reward beneficiary** (`RewardLedger.member_id`, `GET /rewards/summary`, `POST /rewards/redeem`, `quest_service.py::claim_quest`).

Because all five share `users.id`:
- Passive household members (children, partners without logins) and temporary guests **cannot** be represented as task assignees or reward beneficiaries without creating fake `User` rows with synthetic emails and RBAC roles.
- Multi-Space humans have duplicated `email` values and distinct `users.id` UUIDs per Space, requiring cross-Space `subject_id` pivoting in `app/core/auth.py:65-70,171-176,208-213` and `app/api/spaces.py:60-68`.
- **10 of 11** foreign keys referencing `users.id` have no `ON DELETE` clause (`NO ACTION`), and two (`events.actor_id` and `reward_ledger.member_id`) are `NOT NULL` on append-only tables, blocking hard deletion of any `User` row with history.
- The frontend has **no core member directory endpoint**: `frontend/src/App.tsx:340` sources the app-wide `members` list exclusively from `GET /api/spaces/<space_id>/rewards/summary` (which is gated by the optional `tasks` module!). Disabling `tasks` blanks out member lists across the entire UI.
- All visible user/member labels in the UI render raw `email` (no `display_name` exists), and `ActivityFeed.tsx` never renders or resolves `ev.actor_id`.

---

## 2. Core Identity & Space Tables (`app/models/identity.py`, `migrations/versions/`)

> **[Verified Finding]** Alembic migrations live in `migrations/versions/` (`alembic.ini:5`, `script_location = migrations`), not `alembic/versions/`.

| Table (`Model`) | Column | Model File:Line | Migration File:Line | Type | Nullable | FK / `ON DELETE` | Constraints & Indexes |
|---|---|---|---|---|---|---|---|
| `spaces` (`Space`) | `id` | `app/models/identity.py:21` | `001_initial_schema.py:27,30` | `UUID(as_uuid=True)` | `False` | PK | Primary key |
| `spaces` (`Space`) | `name` | `app/models/identity.py:22` | `001_initial_schema.py:28` | `String(100)` | `False` | — | — |
| `spaces` (`Space`) | `created_at` | `app/models/identity.py:23` | `001_initial_schema.py:29` | `DateTime` (naive) | `False` (001) | — | `server_default=func.now()` |
| `roles` (`Role`) | `id` | `app/models/identity.py:32` | `001_initial_schema.py:35,39` | `UUID(as_uuid=True)` | `False` | PK | Primary key |
| `roles` (`Role`) | `space_id` | `app/models/identity.py:33` | `001_initial_schema.py:36,38` | `UUID` | `False` | `spaces.id` (none) | Overrides `SpaceScopedMixin` without `index=True`; leading col of `uq_space_role_name` |
| `roles` (`Role`) | `name` | `app/models/identity.py:34` | `001_initial_schema.py:37` | `String(50)` | `False` | — | `uq_space_role_name (space_id, name)` (`identity.py:29`, `003:24-26`) |
| `users` (`User`) | `id` | `app/models/identity.py:43` | `001_initial_schema.py:44,50` | `UUID(as_uuid=True)` | `False` | PK | Primary key |
| `users` (`User`) | `space_id` | `app/models/identity.py:44` | `001_initial_schema.py:45,49` | `UUID` | `False` | `spaces.id` (none) | Overrides `SpaceScopedMixin` without `index=True`; leading col of `uq_space_user_subject` |
| `users` (`User`) | `role_id` | `app/models/identity.py:45` | `001_initial_schema.py:46,48` | `UUID` | `False` | `roles.id` (none) | No index; no composite Space FK enforcing `role.space_id == user.space_id` |
| `users` (`User`) | `subject_id` | `app/models/identity.py:46` | `002_user_subject_id.py:27,29,31` | `String(255)` | **`True`** | — | `ix_users_subject_id` (non-unique); `uq_space_user_subject (space_id, subject_id)` (multiple `NULL`s allowed!) |
| `users` (`User`) | `email` | `app/models/identity.py:47` | `001_initial_schema.py:47` | `String(255)` | `False` | — | **No unique constraint, no index.** Forces `@prp.local` synthetic emails when IdP omits email. |
| `space_modules` (`SpaceModule`) | `space_id` | `app/models/identity.py:65-67` | `010_space_modules.py:37,46,50` | `UUID` | `False` | `spaces.id` (**`CASCADE`**) | Only table of 19 space-scoped tables with `ON DELETE CASCADE` on `space_id`. |

**[Verified Finding] Notable Schema Constraints & Gaps:**
- `SpaceScopedMixin` (`app/models/base.py:11-18`) is inherited by all 19 non-`Space` models.
- No DB-level constraint enforces a single `OWNER` per Space (enforced only in application logic in `app/database.py:111-117`).
- No composite `(space_id, fk_id)` foreign keys exist on any table (tenant consistency of FKs like `users.role_id`, `events.actor_id`, `task_instances.assigned_to`, `reward_ledger.member_id` is enforced only in Python).
- `users` and `roles` have no `created_at` / `updated_at` timestamps.

---

## 3. Exhaustive Foreign Key Inventory Referencing `users.id` (All 11 Columns)

**[Verified Finding]** Every single column in the database referencing `users.id`, classified by its **actual semantic responsibility**:

| # | Table (`Model`) | Column | Model File:Line | Migration File:Line | Nullable | `ON DELETE` | Index / Rel | Semantic Classification | Target Entity (Proposal) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `events` (`Event`) | `actor_id` | `app/models/events.py:17` | `001_initial_schema.py:57,61` | **`False`** | None (`NO ACTION`) | None | **Authenticated actor** + **Historical reference** (append-only) | `space_memberships.id` (preserved 1:1) |
| 2 | `task_definitions` (`TaskDefinition`) | `default_assignee_id` | `app/models/tasks.py:66` | `004_task_knowledge_chaining_system.py:40,56` | `True` | None (`NO ACTION`) | Rel `default_assignee` (`tasks.py:95`) | **Task assignee** / **Domain participant** | `member_profiles.id` |
| 3 | `task_definitions` (`TaskDefinition`) | `last_assigned_member_id` | `app/models/tasks.py:67` | `004_task_knowledge_chaining_system.py:41,57` | `True` | None (`NO ACTION`) | None | **Task assignee** (round-robin cursor) / **Historical reference** | `member_profiles.id` |
| 4 | `task_instances` (`TaskInstance`) | `assigned_to` | `app/models/tasks.py:274` | `004_task_knowledge_chaining_system.py:161,178,185` | `True` | None (`NO ACTION`) | `ix_task_instances_assigned_to`; rel `assignee` (`tasks.py:292`) | **Task assignee** / **Domain participant** (and historical completer on completed tasks) | `member_profiles.id` |
| 5 | `reward_ledger` (`RewardLedger`) | `member_id` | `app/models/tasks.py:317` | `004_task_knowledge_chaining_system.py:199,205,210` | **`False`** | None (`NO ACTION`) | `idx_reward_ledger_member (space_id, member_id, created_at)`; rel `member` (`tasks.py:325`) | **Beneficiary** + **Historical reference** (append-only) | `member_profiles.id` |
| 6 | `shopping_trips` (`ShoppingTrip`) | `completed_by` | `app/models/procurement.py:31` | `005_procurement_restock.py:33,41` | `True` | None (`NO ACTION`) | None | **Authenticated actor** + **Historical reference** | `space_memberships.id` |
| 7 | `procurement_items` (`ProcurementItem`) | `created_by` | `app/models/procurement.py:115` | `005_procurement_restock.py:73,98` | `True` | None (`NO ACTION`) | None | **Authenticated actor** + **Historical reference** | `space_memberships.id` |
| 8 | `item_templates` (`ItemTemplate`) | `created_by` | `app/models/inventory.py:174` | `006_item_templates.py:37,47` | `True` | None (`NO ACTION`) | None | **Authenticated actor** + **Historical reference** | `space_memberships.id` |
| 9 | `recipes` (`Recipe`) | `created_by` | `app/models/food.py:48` | `008_recipes_meal_mvp.py:43,55` | `True` | None (`NO ACTION`) | None | **Authenticated actor** + **Historical reference** | `space_memberships.id` |
| 10 | `meal_plan_entries` (`MealPlanEntry`) | `created_by` | `app/models/food.py:174` | `008_recipes_meal_mvp.py:116,134` | `True` | None (`NO ACTION`) | None | **Authenticated actor** + **Historical reference** | `space_memberships.id` |
| 11 | `media_attachments` (`MediaAttachment`) | `uploaded_by` | `app/models/media.py:47-49` | `009_media_attachments.py:41,53` | `True` | **`SET NULL`** | None | **Authenticated actor** + **Historical reference** | `space_memberships.id` (`ON DELETE SET NULL`) |

**[Verified Finding] Verified Absent Column Names:** No database table contains columns named `user_id`, `assigned_to_id`, `updated_by`, `owner_id`, `redeemed_by`, or `claimed_by`. (`owner_user_id`, `previous_owner_id`, and `new_owner_id` appear only as JSON keys inside `events.payload` in `app/database.py:153,170,265,267`.)

---

## 4. Backend Schema, API & Service Dependencies

### 4.1 Pydantic Schemas (`app/schemas/`)

**[Verified Finding]** Exact inventory across all 9 files in `app/schemas/`:

| File | Schema Class | Line(s) | Identity Field(s) | Semantic Role |
|---|---|---|---|---|
| `app/schemas/events.py` | `EventOut` | L14 | `actor_id: uuid.UUID` | Authenticated actor / Historical reference |
| `app/schemas/inventory.py` | `ItemTemplateOut` | L449 | `created_by: uuid.UUID \| None` | Authenticated actor / Historical reference |
| `app/schemas/procurement.py` | `ProcurementItemOut` | L202 | `created_by: uuid.UUID \| None` | Authenticated actor / Historical reference |
| `app/schemas/procurement.py` | `ShoppingTripOut` | L286 | `completed_by: uuid.UUID \| None` | Authenticated actor / Historical reference |
| `app/schemas/tasks.py` | `TaskDefinitionCreate` / `Update` / `Out` | L193, L236, L290-291 | `default_assignee_id`, `last_assigned_member_id` | Task assignee / Domain participant |
| `app/schemas/tasks.py` | `TaskInstanceCompleteInput` / `ClaimInput` | L318, L340 | `member_id: uuid.UUID \| None` | Task assignee / Beneficiary (currently conflated with actor!) |
| `app/schemas/tasks.py` | `TaskInstanceOut` | L347-348 | `assigned_to: uuid.UUID \| None`, `assigned_to_email: str \| None` | Task assignee + raw email display coupling |
| `app/schemas/tasks.py` | `RewardRedeemInput` | L393 | `member_id: uuid.UUID \| None` | Beneficiary |
| `app/schemas/tasks.py` | `RewardLedgerOut` | L401-402 | `member_id: uuid.UUID`, `member_email: str \| None` | Beneficiary + raw email display coupling |
| `app/schemas/tasks.py` | `MemberRewardBalanceOut` | L417-420 | `member_id`, `email`, `subject_id`, `role_name` | Conflated membership + auth + beneficiary + directory |
| `app/schemas/tasks.py` | `RewardSummaryOut` | L426 | `members: list[MemberRewardBalanceOut]` | Acts as the de facto Space member directory! |

- **[Verified Finding]** `app/schemas/media.py::MediaAttachmentOut`, `app/schemas/food.py::RecipeOut`, and `app/schemas/food.py::MealPlanEntryOut` do **not** expose `uploaded_by` or `created_by` in API responses even though those columns exist in the ORM models.

### 4.2 Authentication & Authorization (`app/core/auth.py`, `app/core/authorization.py`, `app/api/auth.py`, `app/api/spaces.py`)

**[Verified Finding]**
- **`app/core/auth.py::get_current_actor` (L13-236):**
  - Refuses `PRP_AUTH_MODE=development` and `PRP_ALLOW_LEGACY_EMAIL_AUTH=1/true/yes` in `production`/`staging`/`prod` (L27-37).
  - Proxy mode validates `X-PRP-Proxy-Secret` with `hmac.compare_digest` (L138-142), reads `Remote-Subject` / `X-Authentik-Uid` (L144) and `Remote-User` / `X-Authentik-Username` (L145), and resolves a Space-scoped `User` row by `User.subject_id` (or `User.id` UUID with cross-Space pivot via `User.subject_id` at L65-70, L171-176, L208-213). Never falls back to `Remote-Email`.
  - Dev mode fallback (when no header is sent) looks up `subject_id == "dev-owner"`, then `email == "dev@prp.local"`, then first `Role.name == "OWNER"` (L95-133).
- **`app/core/authorization.py::authorize_space_access` (L23-82):**
  - Enforces Space existence (`404`), actor authentication (`401`), `user.space_id == space_id` (non-leaking `404`), `Role` scoped to `space_id` (`403`), and `required_capability in ROLE_CAPABILITIES[role.name]` (`403`):
    - `OWNER`: `{"space:read", "space:write", "space:import", "space:admin"}`
    - `MEMBER`: `{"space:read", "space:write"}`
    - `VIEWER`: `{"space:read"}`
  - Caches `g.current_user` and `g.current_role` (L74-75).
- **`app/api/auth.py::get_current_user_info` (`GET /api/auth/me`, L22-50):** Returns `actor_id` (`str(user.id)`), `email`, `subject_id`, `role`, `space_id`, `capabilities`, `enabled_modules`.
- **`app/api/spaces.py`:**
  - `GET /api/spaces` (L53-101): Joins `Space`–`User`–`Role` filtered by `User.subject_id == actor.subject_id` (or `User.id == actor.id` if `subject_id` is `NULL`).
  - `POST /api/spaces` (L104-161): Clones `actor.subject_id` and `actor.email` into a brand-new `User` row (`OWNER`) in the new Space, emitting `SPACE_OWNERSHIP_INITIALIZED` with `owner_subject_id=actor.subject_id` (L147-157).

### 4.3 Domain Services & Track A Status of Verified Bugs / Coupling Points

**[Verified Finding — Track A Hardening Updates]**
1. **Actor vs. Beneficiary conflation in `complete_task_instance` — [FIXED IN TRACK A on existing `users` model]:**
   - Originally (`bfeac6f`), `app/api/tasks/executions.py:188` passed only `member_id` and `app/services/tasks/executions.py` reused `member_id` as `actor_id` for consumable deductions, recurrence spawning, follow-up creation, and `emit_event(...)`.
   - **Track A Fix:** `complete_task_instance` now accepts `actor_id: uuid.UUID | None = None` (`app/api/tasks/executions.py` passes `actor_id=user.id, member_id=payload.member_id or user.id`), preserving the authenticated caller as `Event.actor_id` across the full chain while crediting `RewardLedger.member_id` and `TaskInstance.assigned_to` to the beneficiary (verified by `tests/test_security_hardening_track_a.py`).
   - **Remaining People Foundations dependency:** Both `actor_id` and `member_id` still reference `users.id`; separating passive household participants still requires `MemberProfile`.
2. **`ROUND_ROBIN` included `VIEWER`s — [FIXED IN TRACK A]:**
   - Originally (`bfeac6f`), `app/services/tasks/common.py:142-146` queried all `User` rows in `space_id` regardless of role.
   - **Track A Fix:** `resolve_assignee_for_definition` now joins `Role` scoped to `space_id` and filters `Role.name.in_(("OWNER", "MEMBER"))`. Explicit participation eligibility for `MemberProfile` remains an open decision (`OD-09`).
3. **Missing Space validation on explicit `assigned_to` trigger — [FIXED IN TRACK A]:**
   - `app/services/tasks/executions.py::create_task_instance` now validates explicit `assigned_to` via `_validate_space_foreign_keys`, and `app/api/tasks/definitions.py::trigger_task_instance_endpoint` returns `400` on cross-Space assignees.
4. **Authorization ordering & ORM Role scoping — [FIXED IN TRACK A]:**
   - Originally (`bfeac6f`), `app/core/authorization.py:36-53` checked `Space` existence (`404`) before authentication (`401`) and trusted eager `user.role` without checking `role.space_id == space_id`.
   - **Track A Fix:** `authorize_space_access` now strictly enforces **1. Auth (`401`) -> 2. Space existence & membership (`404`) -> 3. Space-scoped Role & capability (`403`) -> 4. Module availability (`403 MODULE_DISABLED`)**. Blueprint-level `before_request` module guards were moved into per-route `authorize_space_access(..., required_module=...)` across `food.py`, `recipes.py`, `procurement.py`, `quests.py`, and `integrations.py`.
5. **Implicit delegation without policy check — [STILL OPEN (`OD-02`)]:**
   - Any `MEMBER` (`space:write`) can still pass another `User.id` in `complete`, `claim`, or `rewards/redeem` (conservative delegation policy deferred to PO decision `OD-02`).
6. **Read-time email & `subject_id` enrichment in tasks & rewards — [STILL PRESENT]:**
   - `app/api/tasks/common.py:292-299,370,396` attaches `assigned_to_email`, and `app/api/tasks/executions.py:410-452,496-508` (`GET /rewards/summary`) exposes `email`, `subject_id`, `role_name`, and `member_email` to any `space:read` user (remediation requires `MemberProfile` + `OD-08`).
7. **Direct `Event(...)` bypasses in `app/database.py` and `scripts/migrate_user_identities.py` — [FIXED IN TRACK A]:**
   - All 3 direct `Event(...)` sites now route through `emit_event(...)` using strict allowlisted Pydantic schemas (`SpaceOwnershipInitializedPayload`, `SpaceOwnershipTransferredPayload`, `UserSubjectMigratedPayload`) with zero cleartext emails or external subject identifiers. Historical pre-Track-A events remain untouched in DB and are redacted on read via `PII_KEY_PATTERNS`.

---

## 5. Frontend Identity Dependencies (`frontend/src/`)

**[Verified Finding]**
- **No user `display_name` exists** anywhere in `frontend/src/` (the only `display_name` symbol is `FoodIngredientGroup.display_name` at `frontend/src/types/food.ts:40`).
- **No `RewardMemberSummary` type exists**; the actual interface is `MemberRewardBalance` (`frontend/src/types/tasks.ts:226-232`).

| File | Line(s) | Identity Dependency | Semantic / Architectural Issue |
|---|---|---|---|
| `frontend/src/types/identity.ts` | L16-35 | `CurrentUser` (`actor_id`, `email`, `subject_id`, `role`, `space_id`, `capabilities`, `enabled_modules`), `SpaceSummary` (`role`, `enabled_modules`) | Conflates auth (`email`, `subject_id`) with membership (`actor_id`, `role`). |
| `frontend/src/types/events.ts` | L1-8 | `ActivityEvent.actor_id` | No display name or actor resolver provided. |
| `frontend/src/types/tasks.ts` | L77-78, L94-95, L135, L176, L194, L218-238 | `default_assignee_id`, `last_assigned_member_id`, `assigned_to`, `assigned_to_email`, `member_id`, `member_email`, `MemberRewardBalance`, `RewardSummary` | Member list is nested inside `RewardSummary` (tasks module). `last_assigned_member_id` is typed but never rendered. |
| `frontend/src/types/inventory.ts` & `procurement.ts` | `inventory.ts:129`, `procurement.ts:36,63` | `ItemTemplate.created_by`, `ProcurementItem.created_by`, `ShoppingTrip.completed_by` | Typed only; never read or rendered in any component. |
| `frontend/src/App.tsx` | L328-353 | `loadAuthAndRewards` calls `fetchCurrentUser` + `fetchRewardSummary` | **Critical coupling:** If `tasks` module is disabled, `/rewards/summary` returns `403 MODULE_DISABLED` -> caught to `null` -> `members` becomes `[]` app-wide! |
| `frontend/src/App.tsx` | L654-666 | `currentUserBalance` matches by `actor_id` or `email`; `canWrite` & `canImportHA` **[FIXED IN TRACK A]** now default to `false` while `currentUser === null` | Fail-closed loading state now matches `canAdmin`. |
| `frontend/src/app/AppHeader.tsx` | L216-225 | **[FIXED IN TRACK A]** Neutral `'…'` / `t.common.loading` fallback while `currentUser === null`; still renders `currentUser.email` once loaded | Raw email display remains until Core `MemberProfile.display_name` is implemented. |
| `frontend/src/components/RewardsPanel.tsx` | L170-207, L388-415 | Renders `{m.email}`, `{m.role_name \|\| 'MEMBER'}`, and `{entry.member_email \|\| entry.member_id}` | Exposes raw emails and raw UUID fallbacks to all Space readers. |
| `frontend/src/features/tasks/TaskDefinitionModal.tsx` | L40, L130, L374, L619-631 | `<select id="task-def-assignee">` renders `{m.email}` from `members: MemberRewardBalance[]` | Depends on `rewards/summary`; displays raw email. |
| `frontend/src/features/tasks/TaskReadyTab.tsx` | L72, L104 | Renders `{inst.assigned_to_email \|\| 'Assigned'}` | Displays raw email directly from API payload. |
| `frontend/src/features/activity/ActivityFeed.tsx` | L1-end (`App.tsx:984-996`) | Receives no `members` or `currentUser`; **`ev.actor_id` is never rendered or resolved** | Violates `ADR-0003` D4 target UX of resolving actor display names at read time. |
| `frontend/src/features/spaces/SpaceModulesModal.tsx` | L130-134, L171-175 | Uses `canAdmin` (`space:admin`) | Clean capability-based gating (no hardcoded role name). |

---

## 6. Scripts & Tests Dependencies

### 6.1 `scripts/` (All 8 Files Audited)

**[Verified Finding]**
- `scripts/entrypoint.prod.sh:7-20,48-52`: Requires `DATABASE_URL`, `PRP_PROXY_SECRET`, `INITIAL_ADMIN_SUBJECT`; runs `alembic upgrade head` then `python scripts/bootstrap_prod.py`.
- `scripts/bootstrap_prod.py:27,48-54,115-121`: Calls `bootstrap_production_database`. Accepts `--name` / `--admin-name` flag but **silently ignores it** (never passed through).
- `scripts/transfer_ownership.py:106-148`: Queries `Space`, `Role` (`OWNER`), `User` (`subject_id`, `email`) for `--dry-run`; delegates to `app.database.transfer_space_ownership`.
- `scripts/migrate_user_identities.py:25-112`: Queries/mutates `User` where `subject_id IS NULL` by `email`; directly instantiates `Event("USER_SUBJECT_MIGRATED")` with cleartext `"email": user.email` (L99-112).
- `scripts/seed_tasks.py:45-55`: Queries first `User` in `DEFAULT_SPACE_ID` for `actor_id`.
- `scripts/e2e_browser_test.py:37-63,163-183,260-262`: Directly creates `Space`, 3 `Role`s, `OWNER` and `VIEWER` `User` rows (`subject_id="dev-owner"` / `"test-viewer-neg"`), sends `"Remote-User": str(viewer_user.id)`, asserts `Event.actor_id is not None`.
- `scripts/test_drag_and_drop.py:30-48`: Directly creates `Space`, `Role("OWNER")`, `User(subject_id="dev-owner", email="dev@prp.local")`.
- `scripts/backup_db.sh`: Pure shell `pg_dump` script; no ORM/identity model references (backup pipeline defects documented in [09_OPEN_DECISIONS_AND_RISKS.md](./09_OPEN_DECISIONS_AND_RISKS.md)).

### 6.2 `tests/` Key Dependencies

**[Verified Finding]**
- `tests/conftest.py:231-263`: Sets `PRP_AUTH_MODE="proxy"` and `PRP_PROXY_SECRET="test-proxy-secret-xyz"`; `sample_user` fixture creates `Role("OWNER")` + `User(subject_id="sub-testuser", email="testuser@example.com")`; `auth_headers` sends `"Remote-User": str(sample_user.id)`.
- `tests/test_authorization.py`: Verifies proxy auth, `Remote-Email` non-precedence, `OWNER`/`MEMBER`/`VIEWER` RBAC, CSRF/Origin, `Event.actor_id == User.id`, and full cross-Space isolation matrix (L502-638).
- `tests/test_hardening_security.py`: Verifies `bootstrap_production_database`, `transfer_space_ownership`, silent email fallback refusal, and `migrate_user_identities.py` (L314-369).
- `tests/test_production_deployment.py`: Verifies `X-Authentik-Uid`/`X-Authentik-Email` via `GET /api/auth/me` (L9-56).
- `tests/test_phase3_infra_and_pii.py`: Verifies `sanitize_payload()` (explicitly asserting `owner_subject_id` is preserved at L183, L203) and static AST audit of `emit_event` calls in `app/` (L234-250).

---

## 7. Migration & Architectural Implications Summary

**[Verified Finding]**
1. **Append-only & FK delete blockers:** `events.actor_id` (`NOT NULL`, `NO ACTION`) and `reward_ledger.member_id` (`NOT NULL`, `NO ACTION`) prevent deleting `users` rows in PostgreSQL. Preserving legacy `users.id` as `space_memberships.id` avoids rewriting `events` and creator FKs.
2. **`reward_ledger` lacks DB-level immutability triggers:** Only ORM `before_update`/`before_delete` listeners exist (`app/models/tasks.py:329-336`), unlike `events` which has PostgreSQL triggers (`001_initial_schema.py:109-125`, `003_strengthen_data_integrity.py:45-51`).
3. **SQLite FK enforcement in tests — [FIXED IN TRACK A]:** `tests/conftest.py` now enables `PRAGMA foreign_keys=ON` on SQLite test connections (exposing and fixing 10 existing test fixtures that added `Space` and `Role` in a single `add_all` without `flush()`). Runtime dev SQLite (`app/database.py:init_engine()`) still does not force `PRAGMA foreign_keys=ON`.
4. **Legacy nullable `subject_id` & non-unique `email`:** `users.subject_id` is nullable (`002_user_subject_id.py:27`) and `users.email` has no uniqueness constraint, creating potential duplicate/unmapped identity rows that require a pre-flight audit before migrating to `UserAccount`.
5. **Timestamp timezone inconsistency:** Tables from `001` (`spaces`, `events`, `containers`, `items`) use timezone-naive `DateTime`, whereas `004`–`010` use `DateTime(timezone=True)`. All new identity/people tables should consistently use `DateTime(timezone=True)`.
