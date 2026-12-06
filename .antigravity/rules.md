# PRP System Architecture & Rules

## Invariants
1. **Space Isolation:** Every domain table MUST contain `space_id` (via `SpaceScopedMixin` in `app/models/base.py`). Cross-space queries are strictly forbidden; use `authorize_space_access` and Space-scoping helpers (`space_scoped_select`, `get_space_entity`, `require_space_entity`) in `app/core/authorization.py`.
2. **Event Immutability:** The `events` and `reward_ledger` tables are append-only. NEVER emit UPDATE or DELETE queries for `events` or `reward_ledger`.
3. **Event Emission & PII Hygiene (`ADR-0003`):** Every state-changing operation MUST emit an event to `events`. Event payloads MUST store only pseudonymous UUIDs (`actor_id`, `entity_id`, `space_id`) and technical diff fields — NEVER cleartext person-PII (names, emails, phone numbers, birth dates, or personal health/allergy data). `app/services/event_service.py` enforces both credential (`SENSITIVE_KEY_PATTERNS`) and person-PII (`PII_KEY_PATTERNS`) redaction.
4. **Auth & Identity:** Identity is provided via proxy headers (`Remote-User`) handled centrally in `app/core/auth.py`. Internal operations use space-scoped authorization in `app/core/authorization.py`.
5. **Space Module Boundaries (`ADR-0003`):** Optional business modules (`inventory`, `tasks`, `procurement`, `food`, `integrations`) are controlled per Space via `space_modules` and `app/core/module_registry.py` (`require_module_enabled` -> `403 MODULE_DISABLED`). Core platform modules (`auth`, `spaces`, `events`, `media`) remain always active.
6. **Storage & Media Hygiene:** All media persistence MUST go through `StorageBackend` (`app/core/storage.py`); API routes and services MUST NOT couple directly to local filesystem paths. All uploaded images MUST be transcoded and stripped of EXIF/GPS/XMP/ICC metadata via `app/services/media_service.py`.
7. **Optional Integration Isolation (`ADR-0001`):** `app/services/ha_importer.py` is an optional integration exposed exclusively through `app/api/integrations.py` (guarded by the `integrations` Space module) and MUST NOT be imported by core or business domain modules.
8. **Food Allergen & Domain Safety:** Missing or unverified allergen metadata (`allergens_verified !== true`) MUST always resolve to `UNKNOWN` ("Ukjent allergeninnhold") and MUST never be treated as safe. Food inventory (`Item.domain == "FOOD"`) shares `Container`/`Item` storage without polluting default `ASSET`/`CONSUMABLE` inventory views or search (`exclude_domain=FOOD` by default in `GET /items/search` and Lager & Bokser).

## Modular Monolith Structure
- **Backend:**
  - `app/core/` — `auth.py`, `authorization.py`, `module_registry.py`, `storage.py`
  - `app/models/` — domain ORM packages (`base.py`, `identity.py`, `events.py`, `inventory.py`, `tasks.py`, `procurement.py`, `food.py`, `media.py`) with full re-export in `__init__.py` for Alembic
  - `app/schemas/` — domain Pydantic v2 packages (`common.py`, `identity.py`, `events.py`, `media.py`, `inventory.py`, `tasks.py`, `procurement.py`, `food.py`)
  - `app/api/` & `app/services/` — domain modules, with large domains split into subpackages (`app/api/tasks/`, `app/services/tasks/`, `app/services/recipes/`)
- **Frontend:**
  - `frontend/src/app/` — lean app shell (`AppHeader.tsx`, `MobileBottomNav.tsx`, `MobileTreeSheet.tsx`, `AppModals.tsx`)
  - `frontend/src/features/<domain>/` — domain feature modules (`spaces/`, `inventory/`, `food/`, `tasks/`, `activity/`)
  - `frontend/src/types/` & `frontend/src/i18n/` — domain-split types and bilingual (`no`/`en`) translation modules

## Tech Stack
- Python 3.12+
- Flask + SQLAlchemy 2.0 (`Mapped` / `mapped_column`)
- Alembic for migrations (`alembic check` must remain zero-drift)
- Pydantic v2 for payload validation
- React 18 + TypeScript + Vite (`React.lazy` module splitting) + Vitest (`npm test`)

## Workspace Hygiene
- Ignore `.obsidian/` folders (including `docs/.obsidian/`): used locally by the Product Owner for Obsidian documentation browsing and excluded via `.gitignore` and `.dockerignore`. Do not read, modify, or commit files inside `.obsidian/`.

## UX & Interaction Invariants
1. `UX-1` (Progressive Capture — `P1`): Every creation flow MUST support 1-field Quick Capture (`Enter`) plus an immediately accessible "Details / Advanced" expansion or modal trigger in the same flow.
2. `UX-2` (Dual Edit Affordance): Every entity row or card across all modules (`Container`, `Item`, `TaskInstance`, `TaskDefinition`, `ProcurementItem`, `ItemTemplate`, `Recipe`, `MealPlanEntry`) MUST open its edit modal on BOTH `onDoubleClick` and an explicit `Edit` (`Edit3`) button (with `e.stopPropagation()` on inner buttons), accompanied by a visible helper hint (`Double-click to edit`).
3. `UX-3` (Modal & Keyboard Parity): Every modal MUST close on `Escape`, auto-focus its primary input on open, and guard against double submission.
4. `UX-4` (Single-Click Context vs. Double-Click Edit): Single-clicking selects or scopes context; double-clicking opens the property editor.
