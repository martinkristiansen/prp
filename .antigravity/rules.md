# PRP System Architecture & Rules

## Invariants
1. Space Isolation: Every table MUST contain `space_id`. Cross-space queries are strictly forbidden.
2. Event Immutability: The `events` and `reward_ledger` tables are append-only. NEVER emit UPDATE or DELETE queries for `events` or `reward_ledger`.
3. Event Emission: Every state-changing operation MUST emit an event to `events`.
4. Auth & Identity: Identity is provided via proxy headers (`Remote-User`). Internal operations use space-scoped authorization.
5. Food Allergen & Domain Safety: Missing or unverified allergen metadata (`allergens_verified !== true`) MUST always resolve to `UNKNOWN` ("Ukjent allergeninnhold") and MUST never be treated as safe. Food inventory (`Item.domain == "FOOD"`) shares `Container`/`Item` storage without polluting default `ASSET`/`CONSUMABLE` inventory views or search (`exclude_domain=FOOD` by default in `GET /items/search` and Lager & Bokser).

## Tech Stack
- Python 3.12+
- Flask + SQLAlchemy 2.0 (Mapped / mapped_column)
- Alembic for migrations
- Pydantic v2 for payload validation

## UX & Interaction Invariants
1. `UX-1` (Progressive Capture — `P1`): Every creation flow MUST support 1-field Quick Capture (`Enter`) plus an immediately accessible "Details / Advanced" expansion or modal trigger in the same flow.
2. `UX-2` (Dual Edit Affordance): Every entity row or card across all modules (`Container`, `Item`, `TaskInstance`, `TaskDefinition`, `ProcurementItem`, `ItemTemplate`, `Recipe`, `MealPlanEntry`) MUST open its edit modal on BOTH `onDoubleClick` and an explicit `Edit` (`Edit3`) button (with `e.stopPropagation()` on inner buttons), accompanied by a visible helper hint (`Double-click to edit`).
3. `UX-3` (Modal & Keyboard Parity): Every modal MUST close on `Escape`, auto-focus its primary input on open, and guard against double submission.
4. `UX-4` (Single-Click Context vs. Double-Click Edit): Single-clicking selects or scopes context; double-clicking opens the property editor.