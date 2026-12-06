# Personal Resource Planner (PRP)

PRP is a self-hosted, modular resource management application for individuals, households and shared spaces. It helps users understand what they have, where it is, what needs to be done and how to do it — without requiring a complete inventory before the application becomes useful.

The project began with **Find My Stuff**, an inventory and location-management MVP, and has expanded into a **Home & Today** operational overview, **inventory & containers**, **food inventory, recipes & meal planning**, **tasks & KCS knowledge**, and **procurement & restock** with **proactive lifecycle alerts** across five primary modules (`Home & Today`, `Inventory & Boxes`, `Food & Shelf Life`, `Tasks & KCS`, and `Shopping / Procurement`) and multi-Space start-from-scratch onboarding.

**Status:** Active MVP + Platform Integrity Release (`STAB-01`) · application version `0.1.0` · snapshot 2026-12-06 (`293` backend & PG16 concurrency tests, Vitest frontend unit tests, Playwright E2E smoke suite, Alembic revision `016`). Live production deployment (`OPS-GATE-01`) and 14-day household dogfooding remain separate operational gates.

![PRP Home & Today overview (Dark Mode)](screenshots/01_today_overview_dark.png)

## Screenshots

### Desktop (Dark & Light Modes)

| Inventory, Nested Containers & Photo Thumbnails (Light) | Food Inventory, FEFO Lots & Recipes (Dark) |
| :---: | :---: |
| ![Inventory & Boxes](screenshots/02_inventory_and_boxes.png) | ![Food & Recipes](screenshots/03_food_and_recipes.png) |
| **Tasks, KCS, Lifecycle Alerts & Rewards Ledger (Dark)** | **Shopping List & Automatic Restock (Light)** |
| ![Tasks, KCS & Rewards](screenshots/04_tasks_kcs_rewards.png) | ![Shopping & Procurement](screenshots/05_shopping_procurement.png) |

<details>
<summary><strong>Household People, Passive Residents & Temporary Guests</strong></summary>

![Household People & Guests](screenshots/06_people_and_guests.png)

</details>

### Mobile (`390×844` Responsive & Bottom-Sheet Drawers)

| Today Overview | Inventory Drawer (Light) | Shopping List |
| :---: | :---: | :---: |
| <img src="screenshots/07_mobile_today.png" alt="Mobile Today Overview" width="240" /> | <img src="screenshots/08_mobile_inventory_drawer.png" alt="Mobile Inventory Drawer" width="240" /> | <img src="screenshots/09_mobile_shopping.png" alt="Mobile Shopping List" width="240" /> |

## Features

### Inventory — Find My Stuff

- Nested containers representing rooms, shelves, boxes and other storage locations.
- Domain classification (`ASSET`, `CONSUMABLE`, `FOOD`) keeping everyday groceries out of default asset search and container views unless explicitly included.
- Quick Capture with name-only registration, sensible defaults and optional advanced properties.
- Reusable item templates (`ItemTemplate`) with one-click apply, save-from-item and starter catalogs.
- Batch Paste for registering multiple items in one operation.
- Global search, location paths and navigation to matching resources.
- Drag-and-drop movement and guided placement (`Plasser i` / `Vis alt`) of items and containers, with compatibility filtering, machine-readable validation error codes and circular hierarchy protection.
- Structured metadata, category icons, quantities, lifecycle status and documentation links.
- Space-isolated shared `ImagePicker` (`PRP-CAP-040`): camera capture, file upload, and optional server-side representative image search (`wikimedia` zero-key or `brave` with server-side API key) across items, containers, food, recipes, and tasks — with SSRF-safe signed-token import, EXIF/GPS-stripped WebP + `160×160` thumbnails via `StorageBackend`, `ACTUAL_PHOTO` vs. `REPRESENTATIVE` badges, preserved licensing/attribution metadata, and `+3`/`+1` `RewardLedger` points.
- Global and context-scoped activity history.

### Tasks & Knowledge

- Reusable task definitions and individual task instances, with Quick Task Capture.
- KCS-inspired knowledge: checklists, pitfalls, equipment requirements and draft/verified status.
- Fixed, floating and triggered recurrence; snooze and skip workflows.
- Task chaining with delayed follow-up tasks and cycle validation.
- Resource requirements linked to specific inventory items or generic ingredients/templates (`template_id` / `ingredient_key` + `unit`), with automatic unit-normalized FEFO (*First Expired, First Out*) consumable deductions on completion.
- Direct assignment, round-robin distribution, bounty pools and an append-only reward ledger.
- Optional household and laundry task catalog.

### Procurement & Restock

- Mobile-first shopping list (`ShoppingTrip`, `ProcurementItem`) with one-field Quick Capture, offline local queue/retry and one-click trip completion.
- Idempotent automatic restock suggestions when task consumption or stock updates bring quantity to zero or below `restock_threshold` (aggregated across active lots for food).
- Atomic receipt into linked items, preferred containers or separate food expiry lots.

### Food Inventory, Recipes & Meal Planning

- Dedicated **Food & Shelf Life** module with `Inventory`, `Recipes` and `Meal Plan` sub-views reusing core `Container` and `Item` storage without creating a parallel inventory silo.
- Four stock precision levels (`CONFIRMED`, `ESTIMATED`, `AVAILABLE_ONLY`, `UNCONFIRMED`) for low-friction maintenance.
- Multi-lot FEFO consumption (with `ts`/`ss`/`dl`/`l`/`g`/`kg` unit conversion), opened-package tracking, kitchen location bootstrap and explicit food waste logging (`FOOD_WASTED` with waste reason, distinct from normal consumption).
- Standalone `Recipe` and `RecipeIngredient` library (`P1` Quick Capture + Norwegian starter recipes), dynamic serving scaling, live stock matching and rule-based suggestions prioritizing expiring/opened items.
- Lightweight `MealPlanEntry` planning, idempotent one-click **Send missing to shopping list** (`source="MEAL_PLAN"`), and one-click **Cook now** with FEFO deduction, optional leftover lot creation, KCS experience notes and optional `TaskDefinition` linking.
- Hard allergen safety invariant: missing or unverified allergen metadata always resolves to `UNKNOWN`, never safe, and recipes with incomplete allergen verification are excluded by default when filtering out allergens.

### Shared context & integrations

- Shared proactive lifecycle alerts (`expiry_date`, `warranty_until`, `next_service_date`) across assets, consumables and food, with idempotent one-click follow-up task creation.
- Bidirectional navigation between inventory and tasks, including location-specific tasks and low-stock resource warnings.
- Shared identity, activity feed, rewards panel (with optional, hideable Data Quality Quests) and bilingual `NO` / `EN` interface with unified **Home & Today** overview and mobile bottom-sheet drawers.
- Space-scoped authorization and role-based access control.
- Home Assistant import with preview and configurable trusted endpoints.

## Product principles

| Principle | Design intent |
| --- | --- |
| **Capture first. Enrich progressively. Ask only what matters.** | Make useful registration possible with minimal input. |
| **Capture through action. Reuse across domains.** | Reuse information generated by existing activities. |
| **Maintain through use.** | Keep resource information current through normal operations. |
| **Integrate where users already are.** | Support existing workflows without making external services mandatory. |

See [Product Vision & Principles](docs/PRODUCT_VISION_AND_PRINCIPLES.md) for the full product direction.

## Architecture

PRP is a modular monolith with a React single-page application, a Flask REST API and a relational database. Inventory, tasks, procurement, food shelf life and lifecycle alerts share the same resource context, transactional service layer, identity boundary and domain-event history.

```mermaid
flowchart TD
    U["Browser / React SPA"] --> A["Flask REST API"]
    A --> B["Authentication and space-scoped authorization"]
    B --> I["Inventory, templates & media"]
    B --> T["Tasks and knowledge"]
    B --> P["Procurement and restock"]
    B --> F["Food and shelf life"]
    B --> L["Lifecycle alerts"]
    B --> H["Home Assistant import"]
    I --> S["Shared transactional inventory and unit services"]
    T -->|"FEFO requirements and deductions"| S
    P -->|"Trip receipt and restock triggers"| S
    F -->|"FEFO consumption, waste and precision"| S
    H --> S
    L -->|"Read dates and create tasks"| T
    S --> D[("Relational database")]
    T --> D
    P --> D
    L --> D
    S --> E["Domain event log"]
    T --> E
    P --> E
    F --> E
    L --> E
    T --> R["Reward ledger"]
    E --> D
    R --> D
```

The main domain entities are `Space`, `SpaceModule`, `Role`, `UserAccount`, `SpaceMembership`, `MemberProfile`, `Container`, `Item`, `ItemTemplate`, `MediaAttachment`, `Recipe`, `RecipeIngredient`, `MealPlanEntry`, `TaskDefinition`, `TaskInstance`, `TaskResourceRequirement`, `RecurrenceRule`, `TaskFollowUpRule`, `ShoppingTrip`, `ProcurementItem`, `Event` and `RewardLedger`.

A `Space` defines the shared resource and authorization context. Containers represent locations; items represent physical resources classified by domain (`ASSET`, `CONSUMABLE`, `FOOD`). Shared transactional services (`inventory_service` and `unit_service`) normalize units and keep stock updates, lot splits and restock triggers consistent across modules. Task definitions describe reusable work and can reference containers, assets or generic ingredients/templates resolved at runtime with FEFO. Task instances represent concrete executions. Events and reward entries provide append-only history alongside the current relational state.

### Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Lucide |
| Backend | Python 3.12+, Flask, Pydantic v2, SQLAlchemy 2, Pillow |
| Database | SQLite for local development; PostgreSQL 16 in Docker Compose |
| Schema migrations | Alembic |
| Testing | pytest (SQLite + PostgreSQL 16 concurrency), Vitest + React Testing Library, Playwright E2E smoke suite |
| Production | Docker Compose (pinned images & `requirements.txt`), Gunicorn, Caddy, Authentik |
| CI | GitHub Actions: SQLite & PG16 tests, Alembic migration/restore verify, Vitest + SPA build, Docker build, Playwright E2E |

## Getting started

### Prerequisites

- Python 3.12 or newer
- Node.js 20 and npm (matching CI)
- Docker Compose only if using PostgreSQL locally or deploying the production stack

Run the following commands from the repository root. The quickest development setup uses a local SQLite database and does not require an external identity provider.

### 1. Start the backend

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
$env:HOST = "127.0.0.1"
python main.py
```

**Linux/macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
HOST=127.0.0.1 python main.py
```

Copy the environment template only on initial setup; do not overwrite an existing configuration. The default local database is `prp_dev.db`. The development startup bootstraps the schema, default Space, roles, development user and demo hierarchy.

The backend listens on `http://localhost:5000`. Check `http://localhost:5000/health` for the application health endpoint.

### 2. Start the frontend

In a second terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open **http://localhost:3000**. Vite proxies `/api` requests to the backend on port 5000.

Development authentication binds requests to a local development user. Keep this setup on the local machine; it is not a public deployment configuration.

### 3. Try a complete workflow

1. Create a container representing a room or storage location.
2. Register an item using Quick Capture, then add details if needed.
3. Find the item using global search or move it to another container.
4. Create a task associated with that location, asset or generic resource/ingredient.
5. Add a checklist or inventory resource requirement and complete a task instance.
6. Inspect the activity feed and reward balance, where applicable.
7. Queue needed items on the shopping list and complete a trip in one click, or track food expiry lots, FEFO consumption and proactive lifecycle alerts in the Food & Shelf Life view.

The optional household task catalog, starter item/food templates and kitchen locations can be seeded directly from the UI (`More` menu / Food module). The task catalog can also be seeded after database bootstrap from the repository root with the Python environment activated:

```bash
python scripts/seed_tasks.py
```

Use `--no-instances` to seed definitions and rules without initial open instances.

### Optional: PostgreSQL for local development

The default `docker-compose.yml` starts PostgreSQL only, not the complete application.

```bash
docker compose up -d postgres
```

Set `DATABASE_URL` in `.env` to match your local database credentials (example using the development template defaults):

```dotenv
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/prp_db
```

Then start the backend and frontend as above. The development Compose configuration publishes port 5432; restrict access to trusted development environments and do not reuse these default credentials in production.

## Configuration

Use [`.env.example`](.env.example) for development and [`.env.production.example`](.env.production.example) for production. Never commit actual `.env` files, credentials or database backups.

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | Development, staging or production environment |
| `PRP_AUTH_MODE` | Local development identity or trusted proxy authentication |
| `DATABASE_URL` | Application database connection |
| `TEST_DATABASE_URL` | Optional isolated test database connection |
| `PRP_IDENTITY_PROVIDER` | Trusted identity provider namespace (e.g. `authentik-prod`, `dev-local`) |
| `PRP_PROXY_SECRET` | Shared secret for the trusted reverse proxy boundary |
| `PRP_ALLOWED_ORIGINS` | Trusted browser origins |
| `PRP_ALLOW_LEGACY_UUID_AUTH` | Must remain `0` in production/staging (strict subject-only auth) |
| `INITIAL_ADMIN_SUBJECT` | Verified provider-issued stable identifier for initial production owner |
| `INITIAL_ADMIN_EMAIL` | Email associated with the initial owner |
| `DEFAULT_SPACE_ID` | Default Space identifier |
| `PRP_HA_TRUSTED_ENDPOINTS` | Explicitly trusted Home Assistant endpoints |
| `PRP_ALLOW_PRIVATE_HA` | Controls access to private-network Home Assistant endpoints |
| `PRP_UPLOADS_DIR` | Directory for space-isolated WebP media and thumbnails (defaults to `./uploads` locally and `/data/uploads` in production) |
| `PRP_IMAGE_SEARCH_PROVIDER` | Optional representative image search provider (`wikimedia` or `brave`); disabled by default when empty |
| `PRP_BRAVE_SEARCH_API_KEY` | Server-side Brave Search API key (required only when `PRP_IMAGE_SEARCH_PROVIDER=brave`; never exposed to clients) |

## Tests and development checks

From the repository root, with the Python environment activated:

```bash
python -m pytest -v
```

The default test database is isolated in-memory SQLite. If using `TEST_DATABASE_URL`, follow the test database naming and isolation requirements in `.env.example`. Never point tests at production or a database containing valuable data.

Test, type-check, and build the frontend:

```bash
cd frontend
npm ci
npm test
npm run build
```

The [CI workflow](.github/workflows/ci.yml) runs backend SQLite & PostgreSQL 16 suites, Alembic migration/backup-restore verification, frontend unit tests & production build, Docker image build, and the portable Playwright E2E smoke suite (`scripts/e2e_smoke_suite.py`).

## Production deployment

The documented deployment uses Proxmox LXC containers, Caddy as the reverse proxy and Authentik for forward authentication. The production Compose stack includes:

- `prp-app`: Gunicorn serving the Flask API and compiled React frontend on port 8000, with the persistent `prp_uploads_data` volume mounted at `/data/uploads` for space-isolated WebP media and thumbnails.
- `postgres`: PostgreSQL on an internal Docker network with persistent storage (`prp_postgres_data`).
- `prp-backup`: periodic compressed PostgreSQL dumps with configurable retention (daily and 14 days by default). Back up the `prp_uploads_data` volume alongside `pg_dump` (or via Proxmox LXC/PBS snapshots) so uploaded images are preserved with database records.

After completing the identity provider, network and environment configuration in the [Production Deployment Runbook](docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md), start the stack with:

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml logs -f prp-app
```

The production entrypoint waits for PostgreSQL, applies `alembic upgrade head`, bootstraps the production owner and starts Gunicorn.

**Security requirements:** production and staging require PostgreSQL and proxy authentication. Development authentication and Flask debug mode are forbidden. Configure a strong proxy secret, forward only verified identity claims, remove client-supplied identity headers at the proxy and restrict direct access to the application port. Initial ownership must use the provider-issued stable subject, not email alone. Review the [Caddy configuration example](deploy/Caddyfile.example) and test backup restoration before relying on the deployment.

## Repository structure

```text
.
├── .antigravity/rules.md      # Architectural and UX invariants
├── .github/workflows/ci.yml  # Automated checks
├── app/
│   ├── api/                  # REST endpoints (including app/api/tasks/ package)
│   ├── core/                 # Auth, Space authorization, module_registry and StorageBackend
│   ├── models/               # Domain-split SQLAlchemy ORM models (re-exported in __init__.py)
│   ├── schemas/              # Domain-split Pydantic v2 validation schemas
│   ├── services/             # Domain services (including tasks/ and recipes/ packages), media, events and optional HA import
│   ├── database.py           # Database setup and bootstrap
│   └── database_safety.py    # Database safety checks
├── frontend/src/
│   ├── api/                  # HTTP clients
│   ├── app/                  # Lean application shell (header, bottom nav, mobile tree sheet, modal registry)
│   ├── features/             # Domain feature modules (spaces, inventory, food, tasks, activity)
│   ├── components/           # Shared UI components, modals and Home/Today / Procurement views
│   ├── i18n/                 # Bilingual NO / EN domain-split translations and locale context
│   ├── types/                # Domain-split frontend TypeScript types
│   ├── utils/                # UI and hierarchy helpers
│   └── App.tsx               # Application shell with module-driven navigation and React.lazy code-splitting
├── migrations/versions/      # Alembic schema history
├── docs/                     # Product, architecture and release documents
│   └── adr/                  # Architecture Decision Records
├── scripts/                  # Bootstrap, backup, maintenance and browser tests
├── tests/                    # Backend regression and security tests
├── screenshots/              # Desktop & mobile UI showcase screenshots
├── deploy/                   # Reverse proxy configuration example
├── main.py                   # Local backend entry point
├── Dockerfile                # Multi-stage production build
├── docker-compose.yml        # Local PostgreSQL
├── docker-compose.prod.yml   # Production stack
└── LICENSE                   # GNU Affero General Public License v3.0
```

## Developer orientation

Start with the product principles and architecture rules before changing the domain model. Then trace a single workflow from the frontend component through the API, validation, services and database models. Use the corresponding tests as behavioral contracts.

| Starting point | What to learn |
| --- | --- |
| [`app/__init__.py`](app/__init__.py) | Application factory, middleware and blueprint registration |
| [`app/core/`](app/core/) | Proxy auth (`auth.py`), Space authorization & scoping (`authorization.py`), per-Space module registry (`module_registry.py`), `StorageBackend` (`storage.py`) and strict public-egress SSRF client (`outbound_http.py`) |
| [`app/models/`](app/models/) | Domain-split ORM relationships and persistence (`identity`, `inventory`, `tasks`, `procurement`, `food`, `events`, `media`) |
| [`app/schemas/`](app/schemas/) | Domain-split Pydantic v2 request/response contracts |
| [`app/api/spaces.py`](app/api/spaces.py) | Multi-space listing, start-from-scratch empty Space creation and per-Space module toggling |
| [`app/api/items.py`](app/api/items.py) | Inventory operations, domain search filtering and capture workflow |
| [`app/services/inventory_service.py`](app/services/inventory_service.py) | Shared transactional item mutations, placement checks and unit-aware stock updates |
| [`app/services/media_service.py`](app/services/media_service.py) | `StorageBackend`-backed image upload & representative import (`image_search_service.py`), Pillow EXIF/GPS stripping, WebP/thumbnail conversion and `+3`/`+1` media points |
| [`app/services/event_service.py`](app/services/event_service.py) | Space-isolated append-only event emission with credential and person-PII redaction |
| [`app/services/quest_service.py`](app/services/quest_service.py) | Optional, idempotent Data Quality Quests integrated with append-only `RewardLedger` |
| [`app/services/tasks/`](app/services/tasks/) | Task definitions, executions, FEFO deduction, recurrence, chaining and rewards |
| [`app/services/procurement_service.py`](app/services/procurement_service.py) | Shopping trips, receipt routing and idempotent restock suggestions |
| [`app/services/food_service.py`](app/services/food_service.py) | Ingredient grouping, FEFO consumption, precision levels, waste and allergen safety |
| [`app/services/recipes/`](app/services/recipes/) | Recipes CRUD, ingredient matching/allergen safety, meal plan shopping bridge and cooking |
| [`app/services/lifecycle_service.py`](app/services/lifecycle_service.py) | Shared expiry, warranty and service alerts with one-click task creation |
| [`app/services/ha_importer.py`](app/services/ha_importer.py) | Optional Home Assistant import module (isolated behind `integrations` Space module) |
| [`frontend/src/App.tsx`](frontend/src/App.tsx) | Lean application shell, module-driven navigation (`enabled_modules`), `React.lazy` views and cross-module coordination |
| [`frontend/src/features/`](frontend/src/features/) | Modular frontend feature domains (`spaces`, `inventory`, `food`, `tasks`, `activity`) |
| [`frontend/src/components/TodayView.tsx`](frontend/src/components/TodayView.tsx) | Calm daily overview and start-from-scratch onboarding entry point |
| [`tests/`](tests/) | Regression, authorization and workflow expectations |

### Development invariants

Read [`.antigravity/rules.md`](.antigravity/rules.md) before implementing changes, including when using AI coding agents.

- Enforce Space isolation and server-side authorization for domain operations.
- Preserve append-only event and reward history; record domain state changes through events.
- Enforce the food allergen and domain safety invariant: missing or unverified allergen metadata must resolve to `UNKNOWN` (never safe), and `FOOD` items remain excluded from default general asset views and search unless explicitly included.
- Preserve one-field Quick Capture and progressive disclosure of advanced properties.
- Maintain consistent explicit edit and double-click edit affordances, keyboard behavior and submission guards.
- Add or update regression tests for affected behavior, and use Alembic for production schema evolution.

## Documentation and roadmap

Start at the **[Documentation Hub](docs/README.md)** for the full index (structured for GitHub and Obsidian).

| Document | Purpose |
| --- | --- |
| [Installation & User Guide](docs/INSTALLATION_AND_USER_GUIDE.md) | Local quickstart, self-hosted setup summary, and module-by-module user walkthrough |
| [Product Vision & Principles](docs/PRODUCT_VISION_AND_PRINCIPLES.md) | Product direction and core design principles (`P1`–`P4`) |
| [Extended Product Vision: Food & Economy](docs/EXTENDED_PRODUCT_VISION_FOOD_AND_ECONOMY.md) | Cross-domain product vision across Assets, Tasks, Food and Economy (`EPIC 6`–`7`) |
| [Future Vision: The Learning Household](docs/FUTURE_VISION_THE_LEARNING_HOUSEHOLD.md) | Exploratory long-term vision (*Manage → Develop → Learn*): progression, cognitive accessibility, Recovery by Design, and double-loop learning *(Draft)* |
| [Backlog](docs/BACKLOG.md) | Groomed candidate backlog (`#1`–`#20`), active Discovery Gates, Feature Request inbox, and DoR |
| [Risk Register](docs/RISK_REGISTER.md) | Living operational, security, privacy, migration, and product risk register |
| [Project History](docs/PROJECT_HISTORY.md) | Narrative thread of delivered milestones and design constraints carrying forward |
| [Architecture & Contracts](docs/ARCHITECTURE_AND_CONTRACTS.md) | Living 3-entity identity, authorization, concurrency, ledger privacy, and rollback contracts |
| [Production Deployment Runbook](docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md) | Proxmox LXC + Docker + Caddy + Authentik deployment, `OD-13` migrations, and backup/restore |
| [Privacy & Retention Runbook](docs/PRIVACY_AND_RETENTION_RUNBOOK.md) | Self-service export vs. GDPR DSAR, profile/account erasure, and 14-day backup retention |
| [Architecture Decision Records (`docs/adr/`)](docs/adr/) | Permanent ADRs (`ADR-0001` through `ADR-0004`) |

Completed specs, early release baselines, discovery packs, and `STAB-01` audit registers are preserved under [`docs/archive/`](docs/archive/).

Future capabilities include private event visibility in shared spaces (`PRP-CAP-035`), personal resource economy foundations — commitments, asset TCO and acquisition planning (`EPIC 6`), local PDF manual uploads (`PRP-CAP-024B`), staged slot and containment modeling (`ADR-0002`), receipt/CSV observation staging, and broader integrations (`ADR-0001`). These future capabilities are product opportunities, not commitments or claims of implemented functionality.

The [Backlog](docs/BACKLOG.md) and [Risk Register](docs/RISK_REGISTER.md) are the primary references for upcoming work and open gates. A successful build or test suite does not replace household dogfooding, multi-user validation, or live production acceptance (`OPS-GATE-01`).

## License

Copyright (C) 2026 Martin Kristiansen

Personal Resource Planner (PRP) is free software: you can redistribute it and/or modify it under the terms of the **GNU Affero General Public License** as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version (`AGPL-3.0-or-later`).

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the [LICENSE](LICENSE) file for the full license text.
