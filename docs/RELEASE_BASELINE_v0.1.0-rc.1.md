# PRP – Release Baseline & Technical Reference

**Product:** Personal Resource Planner (PRP)  
**Version:** v0.1.0  
**Release Identifier:** v0.1.0-rc.1  
**Milestone:** MVP Stabilization & Acceptance  
**Release Date:** October 15, 2026  
**Git Branch:** `main`  
**Git Tag:** `v0.1.0-rc.1`  
**Status:** **CONDITIONAL GO** (Pending Staging / Production Infrastructure Acceptance)

---

## 1. Executive Summary

This document establishes the frozen, immutable, and reproducible reference baseline for the **Personal Resource Planner (PRP) v0.1.0 Release Candidate 1**.

The MVP implementation has completed all core functional development, architecture stabilization, and release candidate security hardening. Automated verification has confirmed 124 passing backend regression and security tests (100% pass rate), 0 frontend TypeScript errors, and successful browser-based end-to-end acceptance journeys.

The baseline represents the exact functional state of the "Find My Stuff" MVP. All subsequent feature development (EPIC 3) and deployment operationalization (EPIC 2) must branch from this tagged reference commit.

---

## 2. Release Identity & Traceability

| Attribute | Specification |
| :--- | :--- |
| **Product Name** | Personal Resource Planner (PRP) |
| **Release Version** | `0.1.0` |
| **Release Candidate** | `v0.1.0-rc.1` |
| **Git Release Tag** | `v0.1.0-rc.1` |
| **Git Branch** | `main` |
| **Baseline Tag Annotation** | `PRP v0.1.0 Release Candidate 1 – Find My Stuff MVP. Functional MVP completed and application security hardening verified. Conditional GO pending production deployment acceptance.` |
| **Release Verdict** | **CONDITIONAL GO** |
| **Operational Gate** | Production PostgreSQL 14+ deployment and Authentik reverse-proxy verification |

---

## 3. Implemented MVP Capabilities

The baseline encompasses the complete "Find My Stuff" inventory and spatial tracking MVP.

### 3.1 Spaces, Users, and Roles (Multi-Tenancy)
- **Space Isolation:** Strict multi-tenant data partitioning. Every entity is bound to a `space_id`, and queries across space boundaries are prohibited.
- **Role-Based Access Control (RBAC):** Three role tiers per space:
  - `OWNER`: Full administrative rights, space metadata management, member role assignments, and ownership transfer.
  - `MEMBER`: Read and write permissions for containers, items, movements, and imports.
  - `VIEWER`: Read-only access to space resources, hierarchy, and audit logs.
- **Fail-Closed Authorization:** Access requests for unassociated spaces fail closed with HTTP 404 (preventing enumeration attacks) or HTTP 403.
- **Audited Ownership Administration:**
  - Initial space owner bootstrapping via `scripts/bootstrap_prod.py` mandating a verified subject identifier and emitting `SPACE_OWNERSHIP_INITIALIZED`.
  - Repeat bootstrap with a conflicting subject is rejected with a fatal security refusal.
  - Administrative ownership reassignment via `scripts/transfer_ownership.py` with validation and `SPACE_OWNERSHIP_TRANSFERRED` event logging.

### 3.2 Containers and Hierarchical Organization
- **Flexible Spatial Hierarchy:** Unlimited nesting of arbitrary storage entities:
  - `LOCATION` (e.g., Garage, Workshop)
  - `ZONE` (e.g., Electronics Bench, Storage Bay A)
  - `FURNITURE` (e.g., Steel Rack, Desk)
  - `CONTAINER` (e.g., Component Box, Tool Chest)
  - `GRID` / `SLOT` (e.g., SMD Reel Drawer, Tray B-2)
- **Container Codes:** Explicit identifier codes (`code`) enforced unique per space (`uq_space_container_code`).
- **Active Cycle Prevention:** Both backend validation and frontend tree guards prohibit moving a container into itself or any of its descendant subtrees.

### 3.3 Items and Inventory Management
- **Granular Item Tracking:** Tracks name, description, SKU, quantity (supporting arbitrary decimal precision), and units of measure (e.g., `pcs`, `meters`, `kg`).
- **Lifecycle State Machine:** Distinct item states: `AVAILABLE`, `IN_USE`, `MAINTENANCE`, `RESERVED`, `DEPLETED`.
- **Extensible Metadata:** Freeform string tagging arrays and arbitrary structured JSON metadata attributes (e.g., serial numbers, calibration intervals).

### 3.4 Resource Search & Breadcrumb Navigation ("Find My Stuff")
- **Real-Time Global Search:** Sub-second search indexing across item names, descriptions, tags, and structured JSON metadata.
- **Hierarchical Breadcrumb Resolution:** Search results construct and return the complete ancestral hierarchy (e.g., `Garage > Storage Bay A > Heavy Rack > Box 04`).
- **Visual Highlight Navigation:** Clicking a search result jumps immediately to the containing unit and applies visual highlight styling to the target item.

### 3.5 Item & Container Relocation
- **Atomic Relocation:** Reassigns parent container references atomically.
- **Audit Logging:** Every relocation emits an immutable audit event (`ITEM_MOVED` or `CONTAINER_MOVED`) capturing previous and new locations.

### 3.6 Event Log & Audit History (Append-Only Event Sourcing)
- **Immutable Event Stream:** All state mutations emit events to the `events` table.
- **Engine-Level Immutability Triggers:** Database triggers (`BEFORE UPDATE OR DELETE ON events`) enforce append-only guarantees at the database engine level across both SQLite and PostgreSQL.
- **Paginated Audit Trail:** Dedicated API endpoint providing chronologically ordered, space-scoped audit logs with actor attribution.

### 3.7 Authentication & Security Hardening
- **Reverse-Proxy Integration:** Production authentication delegates identity to an upstream reverse proxy (e.g., Authentik, Authelia) providing `Remote-User` / `Remote-Subject` and `Remote-Email` headers.
- **Proxy Secret Guard:** Upstream requests must present `X-PRP-Proxy-Secret` matching `PRP_PROXY_SECRET`.
- **Strict Legacy Auth Elimination:** Legacy email authentication (`PRP_ALLOW_LEGACY_EMAIL_AUTH`) and silent fallback to email matching are strictly prohibited in `production` and `staging`.
- **CSRF & Origin Protection:** Multi-layer request protection verifying `Sec-Fetch-Site`, explicit `Origin` / `Referer` allowlists, and requiring custom request headers for non-idempotent methods.

### 3.8 Home Assistant Integration (Optional Integration)
- **Area & Entity Ingestion:** Imports HA areas as containers and devices/entities as items.
- **SSRF & DNS Rebinding Protection:** Socket-level IP validation (`SafeHAAdapter`) resolving and validating target IP addresses at actual socket connection time.
- **Preview / Dry-Run Mode:** Allows reviewing additions and changes before applying mutations.
- **Token Scrubbing:** Authentication tokens are sanitized from all application logs and API responses.

### 3.9 React Browser Interface
- **Modern Single-Page Application:** Built with React 19, TypeScript 5.7, TailwindCSS, and Vite.
- **Interactive Spatial UI:** Interactive container tree navigation, modal-based CRUD forms, search dialog with keyboard shortcuts, and relocation controls.

---

## 4. Capability Classification

| Feature / Subsystem | Capability Status | Target Environment | Notes |
| :--- | :--- | :--- | :--- |
| **Spaces, Users, RBAC** | Production-Ready | Production / Staging | Hardened against subject spoofing and unverified claims |
| **Container Hierarchy** | Production-Ready | Production / Staging | Cycle-prevented, unique code constraint enforced |
| **Item Inventory** | Production-Ready | Production / Staging | Supports decimal quantities and custom metadata |
| **Find My Stuff Search** | Production-Ready | Production / Staging | Full breadcrumb resolution and visual highlight |
| **Event Sourcing & Triggers** | Production-Ready | Production / Staging | Append-only triggers active at engine level |
| **Proxy Authentication** | Production-Ready | Production / Staging | Requires reverse proxy injecting subject & secret |
| **CSRF / Origin Guards** | Production-Ready | Production / Staging | Fails closed on cross-origin requests |
| **Home Assistant Importer** | Optional / Integration | Production / Staging | Requires HA instance connectivity and credentials |
| **Development Auth Mode** | Non-Production | Local Dev Only | Prohibited via fail-fast refusal in production/staging |
| **SQLite Fallback** | Non-Production | Local Dev / Tests | Prohibited via fail-fast refusal in production/staging |

---

## 5. Technical Architecture

### 5.1 Technology Stack
```mermaid
graph TD
    Client[Browser / React 19 SPA] -->|HTTPS / REST| Proxy[Reverse Proxy / Authentik]
    Proxy -->|X-PRP-Proxy-Secret + Remote-User| Backend[Flask 3.1.x REST API]
    Backend -->|SQLAlchemy 2.0 ORM| DB[(PostgreSQL 14+ / SQLite)]
    HA[Home Assistant Instance] -.->|Protected Ingestion| Backend
```

- **Backend Runtime:** Python 3.12+
- **API Framework:** Flask 3.1.x, Flask-CORS 4.0.x
- **ORM & Data Layer:** SQLAlchemy 2.0 (declarative mapped models), Alembic 1.13+
- **Frontend Stack:** React 18/19, TypeScript 5.7, Vite 5.4, TailwindCSS 3.4, Lucide Icons
- **Database Engine (Target):** PostgreSQL 14+ (production/staging)
- **Database Engine (Local/Test):** SQLite 3 with runtime triggers

### 5.2 Schema Migrations
The database schema is strictly versioned through Alembic:
1. `001_initial_schema.py`: Initial schema creation (spaces, roles, users, containers, items, events) and append-only database triggers.
2. `002_add_user_subject_id.py`: Adds stable `subject_id` column to users with unique space indexing.
3. `003_strengthen_data_integrity.py`: Enforces container code uniqueness per space, role uniqueness per space, and performance indexes on event timestamps and container hierarchies.

---

## 6. Verification Evidence

### 6.1 Automated Test Execution Summary

| Verification Suite | Command | Total | Passed | Failed | Status |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Backend Regression & Security** | `.\.venv\Scripts\pytest -v` | 124 | 124 | 0 | **PASS** |
| **Hardening & Negative Security** | `pytest tests/test_hardening_security.py` | 32 | 32 | 0 | **PASS** |
| **Frontend Build & Typecheck** | `npm run build` (in `frontend/`) | 1,588 modules | 1,588 | 0 | **PASS** |
| **Alembic Schema Migrations** | `alembic upgrade head` | 3 revisions | 3 | 0 | **PASS** |
| **E2E Browser Journeys** | `scripts/e2e_browser_test.py` | 12 milestones | 12 | 0 | **PASS** |

### 6.2 Key Security Invariants Verified
1. **Repeat Bootstrap Rejection:** Calling `bootstrap_prod.py` on an existing space with a different subject identifier causes a fatal security refusal.
2. **Proxy Authentication Isolation:** Proxy authentication strictly resolves users by stable `subject_id`; silent fallback to email matching is rejected.
3. **Environment Lockout:** Attempting to start the application in `APP_ENV=production` with `PRP_ALLOW_LEGACY_EMAIL_AUTH=1` or `FLASK_DEBUG=1` raises an uncatchable `RuntimeError`.
4. **DNS Rebinding Defense:** Home Assistant adapter rejects DNS-rebound loopback or link-local IP resolutions at the physical socket layer.
5. **Event Immutability:** Engine triggers reject any `UPDATE` or `DELETE` statement targeting the `events` table.

---

## 7. Known Limitations & Deployment Conditions

The current release recommendation is **CONDITIONAL GO**, subject to completion of the following operational deployment conditions:

1. **Production PostgreSQL Deployment:**
   - Execute `alembic upgrade head` against a managed PostgreSQL 14+ cluster.
   - Verify that PostgreSQL triggers (`trg_protect_events_immutability`) install cleanly.
2. **Reverse Proxy & Identity Provider Verification:**
   - Configure Authentik or Authelia to terminate user sessions.
   - Verify that the reverse proxy injects `Remote-User` (or `Remote-Subject`), `Remote-Email`, and `X-PRP-Proxy-Secret`.
   - Ensure the proxy strictly strips any client-supplied `X-PRP-Proxy-Secret` or `Remote-*` headers before proxying.
3. **Production Backup and Disaster Recovery:**
   - Implement scheduled automated `pg_dump` backups and test point-in-time recovery.
4. **Egress Proxy Configuration:**
   - In environments utilizing an upstream forward HTTP/HTTPS proxy (`HTTP_PROXY`), DNS resolution is offloaded to the proxy. Egress IP filtering must be configured directly on the proxy host.
5. **TLS Certificate Trust for Private Home Assistant:**
   - Connecting to internal Home Assistant instances via HTTPS requires installing private internal root certificates into the operating system or pointing `REQUESTS_CA_BUNDLE` to the trusted CA bundle.

---

## 8. Future Development Roadmap

### EPIC 2 – Deployment & Operations
- Production Docker containerization (multi-stage non-root containers for Flask API and Vite Nginx bundle).
- Production Docker Compose and Kubernetes deployment manifests.
- Reverse proxy integration runbooks (Authentik, Traefik, Nginx).
- Centralized metrics, structured JSON logging, and Prometheus/Grafana monitoring.
- Automated disaster recovery test scripts.

### EPIC 3 – Find My Stuff Product Discovery
- Barcode and QR code generation for containers and items.
- Integrated camera scanning for mobile and tablet browsers.
- Bulk CSV and JSON export and import tools.
- Advanced faceted search filters (filtering by lifecycle status, tag combinations, maintenance date).
- Low-stock and maintenance alert notifications.
