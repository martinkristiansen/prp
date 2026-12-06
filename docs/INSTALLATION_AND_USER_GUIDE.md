# PRP — Installation & User Guide

Welcome to **Personal Resource Planner (PRP)** — a self-hosted, modular resource manager for individuals, households, and shared spaces.

This guide covers:
1. [Local Installation (Quickstart)](#part-1-local-installation-quickstart)
2. [Self-Hosted Production Installation](#part-2-self-hosted-production-installation)
3. [User Guide (Daily Workflows)](#part-3-user-guide-daily-workflows)

---

## Part 1: Local Installation (Quickstart)

The fastest way to try PRP on your own machine uses an isolated local SQLite database (`prp_dev.db`) and local development authentication (no external identity provider required).

### Prerequisites
- **Python 3.12+**
- **Node.js 20+** and **npm**
- *(Optional)* **Docker Compose** if you want local PostgreSQL 16 instead of SQLite

### 1. Start the Backend

**Windows (PowerShell):**
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
$env:HOST = "127.0.0.1"
python main.py
```

**Linux / macOS:**
```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
HOST=127.0.0.1 python main.py
```

- On first startup, PRP initializes the database schema, default Space, roles (`OWNER`, `MEMBER`, `VIEWER`), development user, and sample containers.
- Backend API runs at **`http://localhost:5000`** (health check: `http://localhost:5000/health`).

### 2. Start the Frontend

In a second terminal from the repository root:
```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open **`http://localhost:3000`** in your browser. Vite automatically proxies `/api` requests to the Flask backend on port `5000`.

### 3. Optional: Run Against Local PostgreSQL 16
```bash
docker compose up -d postgres
```
Then set `DATABASE_URL` in `.env`:
```dotenv
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/prp_db
```
Restart `python main.py` (or run `alembic upgrade head`).

---

## Part 2: Self-Hosted Production Installation

Production PRP runs as a hardened Docker Compose stack (`prp-app` + `postgres` + `prp-backup`) behind a reverse proxy (**Caddy**) with forward authentication (**Authentik**).

### High-Level Steps
1. **Prepare `.env`:** Copy `.env.production.example` to `.env` on your server and set:
   - `POSTGRES_PASSWORD` (strong random secret)
   - `PRP_PROXY_SECRET` (shared secret sent by Caddy as `X-PRP-Proxy-Secret`)
   - `PRP_ALLOWED_ORIGINS` (your exact `https://prp.yourdomain.tld` origin)
   - `PRP_IDENTITY_PROVIDER` (e.g., `authentik-prod`)
   - `INITIAL_ADMIN_SUBJECT` (your verified Authentik UID — email-only bootstrap is refused in production)
   - *(Optional)* `PRP_IMAGE_SEARCH_PROVIDER` (`wikimedia` for zero-key CC/Public Domain search, or `brave` with `PRP_BRAVE_SEARCH_API_KEY`; leave empty to keep external image search disabled)
2. **Start the Stack:**
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   docker compose -f docker-compose.prod.yml logs -f prp-app
   ```
   The container entrypoint waits for PostgreSQL, runs `alembic upgrade head`, bootstraps the initial `OWNER`, and starts Gunicorn on port `8000`.
3. **Configure Reverse Proxy & Auth:** Use [`deploy/Caddyfile.example`](../deploy/Caddyfile.example) to forward Authentik claims (`X-Authentik-Uid>Remote-Subject`, `X-Authentik-Username>Remote-User`, `X-Authentik-Email>Remote-Email`) and inject `X-PRP-Proxy-Secret`. Restrict direct network access to port `8000`.
4. **Verify Backups:** Confirm `prp-backup` is healthy and run a test restore with `scripts/verify_restore.sh` against a disposable database.

> For complete step-by-step Proxmox LXC, Authentik, Caddy, `OD-13` migration, and restore instructions, see the [Production Deployment Runbook](PRODUCTION_DEPLOYMENT_RUNBOOK.md).

---

## Part 3: User Guide (Daily Workflows)

PRP is designed around **Capture first, enrich progressively** — you never need to inventory your entire house before getting value.

### Language & Theme
- Switch between **Norwegian (`NO`)** and **English (`EN`)** from the **More (`⋯`)** menu in the top-right header (or on the Welcome screen).
- Toggle **Light / Dark mode** directly from the header bar.

### 1. Spaces & Starting From Scratch
A **Space** is an isolated workspace (for example, *Home*, *Cabin*, or *Workshop*).
- Use the **Space Switcher** in the header to switch Spaces or click **Create Space** to start a completely empty Space with zero demo data.
- In an empty Space, the **Welcome Card** guides you through creating your first location (e.g., *Kitchen* or *Storage Room*) and optionally seeding starter kitchen locations, recipes, or household task templates.

### 2. Home & Today (`Today`)
Your calm daily starting point showing:
- **Lifecycle Alerts:** Items expiring soon, warranties ending, or upcoming service dates (with 1-click *Create task*).
- **Ready Tasks:** Open chores and chained follow-up steps.
- **Today's Meal & Suggested Recipes:** Based on what you already have in stock.
- **Shopping List:** Quick-add needed items right from the overview.

![Home & Today overview](../screenshots/01_today_overview_dark.png)

### 3. Inventory & Boxes (`Inventory`)
Organize physical locations and items without upfront complexity:
- **Nested Containers:** Create rooms, shelves, cabinets, and boxes in the tree (on mobile, tap the location drawer button).
- **Quick Capture:** Type an item name and press `Enter` — defaults to `1 pcs` and `AVAILABLE`. Use **Batch Paste** (`4x AA Batteries`) to add a whole list at once.
- **Edit Anywhere:** **Double-click** any row or card (or click the **Edit** button) to add brand, model, serial number, warranty date, service date, manual URL, or restock threshold.
- **Move & Guided Placement:** Drag-and-drop items/containers or use **Move (`Plasser i`)** — PRP highlights compatible locations and prevents circular nesting.
- **Images (`ImagePicker`):** Attach images to items, containers, food, recipes, and task definitions via **Camera**, **Upload**, or optional **Search image** (initialized from the current title, never transmitted externally until you click Search, and requiring explicit confirmation). PRP strips EXIF/GPS metadata server-side, converts to WebP with thumbnails and click-to-zoom lightbox, clearly distinguishes **Actual photos** (`+3` pts) from **Representative images** (`+1` pt), and preserves source/licensing metadata where available.
- **Global Search (`Ctrl+K` / `Cmd+K`):** Jump straight to any item and its full container path. Note: `FOOD` items are excluded from default asset search to keep storage views clutter-free.

![Inventory, nested containers & photo thumbnails](../screenshots/02_inventory_and_boxes.png)

### 4. Food, Recipes & Meal Planning (`Food`)
Manage groceries without creating a separate inventory silo:
- **Stock Tab:** Grouped by ingredient with **FEFO** (*First Expired, First Out*) consumption, opened-package tracking, 4 precision levels (`CONFIRMED`, `ESTIMATED`, `AVAILABLE_ONLY`, `UNCONFIRMED`), 1-tap stock confirmation, and explicit **Log Waste** tracking.
- **Recipes Tab:** Quick-add recipes by title, scale servings dynamically, see live stock match (`AVAILABLE`, `UNCERTAIN`, `PARTIAL`, `MISSING`), and click **Cook now** to deduct ingredients via FEFO (with optional leftover lot creation).
- **Allergen Safety:** Missing or unverified allergen info always displays as **`UNKNOWN`** and is **never** treated as safe when filtering allergens.
- **Meal Plan Tab:** Plan meals by date/slot and click **Send missing to shopping list** (idempotent — won't create duplicate shopping items).

![Food inventory, FEFO lots & recipes](../screenshots/03_food_and_recipes.png)

### 5. Shopping & Procurement (`Shopping`)
- **Quick Capture:** Add items on mobile even with spotty store reception (queued locally and synced when online).
- **Automatic Restock Suggestions:** When task consumption or stock updates drop an item to `0` or below its `restock_threshold`, PRP suggests adding it to the list (1-click approve or dismiss).
- **1-Click Complete Trip:** Check off items in your cart and complete the trip to atomically receive stock into your linked items, preferred containers, or new food expiry lots.

![Shopping list & automatic restock](../screenshots/05_shopping_procurement.png)

### 6. Tasks, Knowledge (KCS) & Rewards (`Tasks`)
- **Quick Task Capture:** Add a task with just a title, or expand **Details** to add KCS checklists, pitfalls, equipment notes, recurrence (`FIXED` RRULE, `FLOATING` interval, or `TRIGGER`), follow-up chains (e.g., *Wash laundry → Hang laundry*), and consumable inventory requirements.
- **Assignment Modes:** `BOUNTY_POOL` (open board), `ROUND_ROBIN` (fair household rotation), or `DIRECT` (assigned to any active linked or passive household profile).
- **Rewards & Data Quality Quests:** Click your points badge in the header to open the **Rewards Panel**. Complete tasks (with optional beneficiary credit for passive family members like children) or claim optional, hideable Data Quality Quests. `OWNER`s can redeem points for themselves or passive household profiles; `MEMBER`s can redeem for themselves.

![Tasks, KCS, lifecycle alerts & Rewards Ledger](../screenshots/04_tasks_kcs_rewards.png)

### 7. Household People, Guests & Privacy (`More → Household & People`)
- **Passive Residents:** `OWNER`s can add household members without logins (e.g., children) so they can be assigned tasks and earn/redeem points.
- **Temporary Guests:** `OWNER`s and `MEMBER`s can create time-bounded `GUEST` profiles with an expiration date. When a guest's access expires, they are automatically blocked until an `OWNER` extends their expiration date.
- **Access & Roles (`OWNER` only):** Grant Space access by verified subject ID, change roles (`OWNER` / `MEMBER` / `VIEWER`), or revoke access (choosing whether to archive the profile or keep it as a passive participant). PRP protects against removing the last effective `OWNER`.
- **Self-Service Privacy:** Any member can export their Space-local profile data as JSON, permanently erase their profile PII (historical events remain intact and display as *"Former member"*), or permanently delete their user account across all Spaces. See the [Privacy & Retention Runbook](PRIVACY_AND_RETENTION_RUNBOOK.md).

![Household people, passive residents & temporary guests](../screenshots/06_people_and_guests.png)

### 8. Mobile Experience
PRP adapts automatically for phone screens with bottom navigation, thumb-friendly Quick Capture, and slide-up bottom-sheet drawers for navigating nested storage locations on the go.

| Today Overview | Inventory Drawer | Shopping List |
| :---: | :---: | :---: |
| <img src="../screenshots/07_mobile_today.png" alt="Mobile Today" width="240" /> | <img src="../screenshots/08_mobile_inventory_drawer.png" alt="Mobile Inventory Drawer" width="240" /> | <img src="../screenshots/09_mobile_shopping.png" alt="Mobile Shopping" width="240" /> |

### 9. Space Modules & Optional Home Assistant Import
- **Modules (`More → Modules`, `OWNER` only):** Turn optional modules (`Inventory`, `Tasks`, `Procurement`, `Food`, `Integrations`) on or off per Space. Core features (`Spaces`, `People`, `Activity`, `Media`, `Search`) always remain available.
- **Home Assistant Import (`More → Import HA`, `OWNER` only):** Preview (dry-run) and import HA Areas as Containers and Devices as Items using your HA URL and a per-request Long-Lived Access Token (never stored on the server).
