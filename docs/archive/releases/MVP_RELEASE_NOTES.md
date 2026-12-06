# PRP "Find My Stuff" MVP - Release Notes & Hardening Specification

**Release:** v0.1.0 (Release Candidate Final)  
**Date:** October 14, 2026  
**Auditor / Roles:** Independent QA Engineer & Skeptical Product Owner  
**Target Environment:** Staging & Production Deployment  

---

## 1. What the MVP Does

The **Personal Resource Planner (PRP) - Find My Stuff MVP** delivers a high-integrity, event-sourced physical resource and inventory management system designed for homelab, workshop, and makerspace environments.

### Core Capabilities
- **Hierarchical Spatial Organization:**
  - Unlimited nesting of arbitrary storage entities: `LOCATION` (e.g. Workshop, Garage), `ZONE` (e.g. Electrical Bay), `FURNITURE` (e.g. Workbench, Heavy-Duty Rack), `CONTAINER` (e.g. Parts Bin, Tool Case), `GRID` / `SLOT` (e.g. SMD Reel Box, Tray B-4).
  - Explicit container codes (`code`) enforced unique per space (`uq_space_container_code`).
  - Active cycle prevention: Both the frontend UI and backend API strictly prevent moving a container into itself or any of its descendants.
- **Rich Item Inventory & Tracking:**
  - Item tracking with arbitrary quantities, decimal scales, and units (`pcs`, `meters`, `kg`, etc.).
  - Lifecycle state machine: `AVAILABLE`, `IN_USE`, `MAINTENANCE`, `RESERVED`, `DEPLETED`.
  - Freeform tagging arrays and arbitrary JSON metadata storage (e.g. brand, model, calibration date).
  - Cross-container movement with full audit tracking.
- **High-Speed Find My Stuff Search & Navigation:**
  - Real-time global item search across names, tags, and structured JSON metadata.
  - Full hierarchical path resolution: Search results return the exact breadcrumb location (e.g. `Garage > Shelf > Parts Organizer`).
  - One-click navigation: Clicking a search result jumps immediately to the containing unit and applies visual highlight styling to the matched item.
- **Append-Only Event Sourcing (Epic A):**
  - All domain mutations (`CONTAINER_CREATED`, `CONTAINER_MOVED`, `ITEM_CREATED`, `ITEM_UPDATED`, `ITEM_MOVED`) emit immutable event records.
  - Immutability is enforced at the database engine level via database triggers (`BEFORE UPDATE OR DELETE ON events`).
- **Strict Role-Based Multi-Tenancy (Epic B):**
  - Complete isolation between `Spaces`.
  - Roles: `OWNER` (full administrative rights), `MEMBER` (read & write), `VIEWER` (read-only).
  - Unauthenticated or unauthorized actors are barred from accessing or modifying space entities, failing closed with 404 (preventing existence enumeration) or 403.
- **Home Assistant Importer Integration:**
  - Optional dry-run/preview mode allowing review of proposed creates, updates, and moves before committing.
  - Secret protection: Tokens are strictly stripped from logs, audit events, and API error responses.

---

## 2. Release Candidate Security Hardening Controls

The following hardening controls were implemented and verified with automated negative security suites:

### 2.1 Secret Hygiene and Repository Isolation
- **Removal of Secrets:** `.env` files and local database artifacts (`*.db`, `*.sqlite`, `*.sqlite3`) are strictly removed from git tracking and ignored via `.gitignore` and `.dockerignore`.
- **Safe Defaults:** `.env.example` provides secure, fail-closed defaults (`FLASK_DEBUG=False`, `APP_ENV=production`, `PRP_AUTH_MODE=proxy`).
- **No Import-Time Side Effects:** Engine creation and session factories are lazily initialized via accessor functions, ensuring importing modules or running CLI tools never triggers unprompted database connections or schema modifications.

### 2.2 Production Bootstrap Ownership Protection & Audited Transfer
- **Bootstrap Tooling:** CLI script [`scripts/bootstrap_prod.py`](file:///C:/Users/Retrogaming/Documents/DevOps/Personal%20Resource%20Planner/scripts/bootstrap_prod.py) provides deterministic initialization of a clean database following Alembic schema migrations. Supports both canonical options (`--space-name`, `--admin-subject`, `--admin-email`, `--admin-name`) and convenient aliases (`--space`, `--subject`, `--email`, `--name`).
- **Verified Identity Enforcement:** Ownership cannot be granted on unverified email claims alone. Bootstrap mandates a provider-issued stable subject identifier (`--admin-subject` or `INITIAL_ADMIN_SUBJECT`).
- **Repeat Bootstrap Ownership Protection:** If a space already has an existing `OWNER` with a differing subject identifier, repeat execution of `bootstrap_production_database` refuses execution with a `FATAL SECURITY REFUSAL: Space already has an active OWNER with a different subject identifier`. Repeated execution with the *same* subject identifier succeeds idempotently without error.
- **Audit Logging:** Initial space bootstrapping emits an immutable audit event (`SPACE_OWNERSHIP_INITIALIZED`).
- **Audited Ownership Transfer:** Ownership reassignment cannot occur via re-bootstrap. It requires an explicit, audited administrative process using [`scripts/transfer_ownership.py`](file:///C:/Users/Retrogaming/Documents/DevOps/Personal%20Resource%20Planner/scripts/transfer_ownership.py). This utility validates the current owner's subject, atomically demotes the previous owner to `MEMBER`, promotes the new subject to `OWNER`, and emits a tamper-evident audit event (`SPACE_OWNERSHIP_TRANSFERRED`).

### 2.3 Strict Removal of Legacy Email Authentication & Stable Identity Mapping
- **Fail-Fast Lockout of Legacy Auth in Production/Staging:** The setting `PRP_ALLOW_LEGACY_EMAIL_AUTH` is strictly prohibited in production and staging environments (`APP_ENV=production` or `staging`). Application startup immediately raises a `RuntimeError` if legacy email auth is enabled.
- **Subject-First Resolution:** The proxy authentication middleware maps authenticated users strictly by provider subject identifier (`subject_id` matching `Remote-Subject` or `Remote-User`).
- **Elimination of Silent Fallback:** Silent fallback to matching user records by email alone is completely eliminated in proxy authentication mode, even if an email address is passed in upstream headers.
- **Audited Migration Tool:** Existing legacy users with null `subject_id` records can only be mapped to provider subject IDs via the audited migration utility [`scripts/migrate_user_identities.py`](file:///C:/Users/Retrogaming/Documents/DevOps/Personal%20Resource%20Planner/scripts/migrate_user_identities.py) with dry-run support, `--list-unmapped` introspection, and explicit database transactions.

### 2.4 CSRF, Origin Validation & Proxy-Managed Sessions
- **Origin Guard (`csrf_and_origin_guard`):** Enforces origin verification on state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`):
  - Blocks cross-site requests via `Sec-Fetch-Site: cross-site`.
  - Performs exact string matching of request `Origin` and `Referer` against configured `PRP_ALLOWED_ORIGINS` (rejecting permissive prefix matching like `https://attacker.com/https://prp.domain`).
  - Rejects missing Origin and Referer headers unless verified custom client header `X-Requested-With: XMLHttpRequest` is provided.
- **Proxy-Managed Session Architecture:** In proxy authentication mode (`PRP_AUTH_MODE=proxy`), authentication tokens and cookies are handled by the reverse proxy. PRP enforces `PRP_PROXY_SECRET` shared secret validation to ensure upstream headers (`Remote-User`, `Remote-Subject`) originate exclusively from the trusted proxy.

### 2.5 Production PostgreSQL Enforcement & Dev Setting Lockout
- **Mandatory PostgreSQL:** In `APP_ENV=production`, `get_engine()` fails fast if `DATABASE_URL` is missing or uses SQLite.
- **Lockdown of Unsafe Development Flags:** Production environments strictly refuse startup if:
  - `FLASK_DEBUG` is set to `True` or `1`.
  - Development bypass `PRP_ALLOW_REMOTE_DEV` is enabled.
  - SQLite fallback `PRP_ALLOW_SQLITE_FALLBACK` is enabled.
  - Allowed origins includes wildcard `*`.
  - `PRP_ALLOW_LEGACY_EMAIL_AUTH` is enabled.

### 2.6 Test Database Isolation
- **Regex Boundary Matching:** `app/database_safety.py` enforces word-boundary regex (`(^|[_.-])test([_.-]|$)`) to identify authentic test databases (e.g. `test_prp`, `prp-test.db`).
- **Rejection of False Positives:** Target names containing "test" as a substring (e.g. `latest_db`, `attestation_db`, `contest_prp`) are rejected from destructive test execution.
- **Production Guard:** Destructive operations and test harness execution are unconditionally forbidden when `APP_ENV=production`.

### 2.7 Home Assistant SSRF Defense & Socket-Level DNS Rebinding Protection
- **Socket-Level Connection Validation:** To defeat Time-of-Check to Time-of-Use (TOCTOU) DNS rebinding attacks, PRP implements a custom HTTP/HTTPS transport adapter (`SafeHAAdapter`). IP addresses are resolved and checked against SSRF restrictions at the exact moment the TCP socket is created (`_safe_create_connection`), guaranteeing that the address contacted is identical to the address validated.
- **Immediate Rebinding Mitigation:** If a hostname initially resolves to a public address but rebinds to loopback (`127.0.0.1`, `::1`), link-local (`169.254.0.0/16`), or metadata services at connection time, the socket connection is aborted immediately with an `SSRFProtectionError`.
- **RFC1918 Private Subnet Protection:** Private IP spaces (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) are blocked by default in production.
- **Trusted Endpoint Policy:** Legitimate homelab and private Home Assistant instances are permitted when explicitly configured via `PRP_HA_TRUSTED_ENDPOINTS` (comma-separated list of hosts/IPs) or `PRP_ALLOW_PRIVATE_HA=1`.
- **Redirect Disabling:** HTTP redirects (`301`, `302`, `307`, `308`) are explicitly disabled (`allow_redirects=False`) to prevent open-redirect SSRF bypasses.
- **Documented Security Limitations:**
  - *TLS Certificate Matching on Private IP Endpoints:* When connecting over HTTPS to private IP addresses or `.local` mDNS domains, standard TLS certificate validation requires an internal CA certificate trusted by the host OS or specified via `REQUESTS_CA_BUNDLE`.
  - *Forward Egress Proxies:* If an outbound HTTP proxy (`HTTP_PROXY`/`HTTPS_PROXY`) is configured at the OS level, TCP socket connection occurs on the proxy host rather than locally, shifting DNS resolution to the upstream proxy. Production deployments utilizing forward proxies must enforce egress filtering rules on the proxy.

---

## 3. Operational Runbooks & Deployment Conditions

Before deploying to staging or production, the following mandatory operational procedures must be followed:

### 3.1 Production Environment Configuration
```ini
APP_ENV=production
FLASK_DEBUG=False
DATABASE_URL=postgresql+psycopg2://prp_user:<STRONG_PASSWORD>@postgres-host:5432/prp_production
PRP_AUTH_MODE=proxy
PRP_PROXY_SECRET=<GENERATE_64_CHAR_HEX_SECRET>
SECRET_KEY=<GENERATE_64_CHAR_HEX_SECRET>
PRP_ALLOWED_ORIGINS=https://prp.yourdomain.local
PRP_HA_TRUSTED_ENDPOINTS=homeassistant.local,192.168.1.50:8123
```

### 3.2 Secret Rotation Procedures
1. **`PRP_PROXY_SECRET` Rotation:**
   - Generate a new 64-character hex secret: `openssl rand -hex 32`.
   - Update reverse proxy configuration with the new `X-PRP-Proxy-Secret` value.
   - Update backend environment variable `PRP_PROXY_SECRET`.
   - Restart reverse proxy and backend containers simultaneously during a scheduled maintenance window.
2. **Database Password Rotation (`DATABASE_URL`):**
   - Alter password in PostgreSQL: `ALTER USER prp_user WITH PASSWORD '<NEW_STRONG_PASSWORD>';`.
   - Update `DATABASE_URL` in the production environment secret store.
   - Gracefully reload/restart PRP backend application workers.
3. **Flask `SECRET_KEY` Rotation:**
   - Generate new random string and update `SECRET_KEY`.
   - Note: Active Flask client sessions (if any cookie-based sessions exist) will be invalidated.
4. **Home Assistant Long-Lived Access Tokens:**
   - Revoke old token in Home Assistant under User Profile > Long-Lived Access Tokens.
   - Issue a new token and provide it only during import execution; tokens are never persisted in PRP database records.

### 3.3 Production Database Provisioning & Administrative Runbooks

#### Step 1: Run Alembic Schema Migrations
```bash
alembic upgrade head
```

#### Step 2: Initialize Space & Verified Owner
```bash
# Using explicit parameters:
python scripts/bootstrap_prod.py \
  --space-name "Main Workshop" \
  --admin-subject "auth-provider-subject-uuid" \
  --admin-email "admin@yourdomain.local" \
  --admin-name "Workshop Admin"

# Or using aliases with explicit database target:
python scripts/bootstrap_prod.py \
  --space "Main Workshop" \
  --subject "auth-provider-subject-uuid" \
  --email "admin@yourdomain.local" \
  --name "Workshop Admin" \
  --db-url "$DATABASE_URL"
```

#### Step 3: Audited Space Ownership Transfer (When Transitioning Roles)
```bash
# Preview transfer:
python scripts/transfer_ownership.py \
  --space-id "<SPACE_UUID>" \
  --current-owner-subject "<CURRENT_OWNER_SUBJECT_UUID>" \
  --new-owner-subject "<NEW_OWNER_SUBJECT_UUID>" \
  --new-owner-email "new-owner@yourdomain.local" \
  --reason "Planned team lead handover" \
  --admin-actor-subject "<ADMIN_EXECUTING_SUBJECT_UUID>" \
  --db-url "$DATABASE_URL" \
  --dry-run

# Execute transfer:
python scripts/transfer_ownership.py \
  --space-id "<SPACE_UUID>" \
  --current-owner-subject "<CURRENT_OWNER_SUBJECT_UUID>" \
  --new-owner-subject "<NEW_OWNER_SUBJECT_UUID>" \
  --new-owner-email "new-owner@yourdomain.local" \
  --reason "Planned team lead handover" \
  --admin-actor-subject "<ADMIN_EXECUTING_SUBJECT_UUID>" \
  --db-url "$DATABASE_URL"
```

#### Step 4: Migrate Legacy Users (If Upgrading Pre-RC Databases)
```bash
# List legacy users missing subject identifiers:
python scripts/migrate_user_identities.py --db-url "$DATABASE_URL" --list-unmapped

# Dry-run validation of mapping JSON:
python scripts/migrate_user_identities.py \
  --db-url "$DATABASE_URL" \
  --mapping-file mappings.json \
  --dry-run

# Apply identity migration:
python scripts/migrate_user_identities.py \
  --db-url "$DATABASE_URL" \
  --mapping-file mappings.json
```

### 3.4 Production Backup & Restore Runbook
> [!IMPORTANT]
> Local automated testing verifies snapshot and restore concepts using SQLite copies. In production environments, database backups and restorations must execute native PostgreSQL tooling.

1. **Snapshot Creation (Automated Cron Job):**
   ```bash
   pg_dump -Fc -v -h postgres-host -U prp_user -d prp_production -f "/backups/prp_$(date +%Y%m%d_%H%M%S).dump"
   ```
2. **Disaster Recovery Restoration:**
   ```bash
   # Stop application traffic
   systemctl stop prp-backend
   # Restore database from snapshot
   pg_restore -c -v -h postgres-host -U prp_user -d prp_production "/backups/prp_TARGET_SNAPSHOT.dump"
   # Verify database migration head
   alembic current
   # Restart application traffic
   systemctl start prp-backend
   ```

---

## 4. Test Verification Tiers vs Infrastructure Deployment Requirements

To ensure clear auditability, verification activities are divided into five distinct tiers:

| Verification Tier | Scope | Status | Notes |
| :--- | :--- | :---: | :--- |
| **Tier 1: Backend Unit & Mocked Tests** | Pytest unit tests with mocks | **PASS (53 tests)** | External HA REST APIs, proxy headers, CSRF guards. |
| **Tier 2: Relational & Domain Logic Tests** | Relational logic, triggers, anti-cycle | **PASS (39 tests)** | Verifies invariants, cascades, and database trigger immutability. |
| **Tier 2b: Release Candidate Security Hardening** | Negative security & regression suite | **PASS (32 tests)** | Ownership conflict refusal, transfer audit, legacy auth lockout, DNS rebinding socket validation. |
| **Tier 3: Browser E2E Journeys** | Playwright Chromium on full stack | **PASS (12 visual journeys + 8 API checks)** | Visual verification of all golden path workflows; artifacts preserved. |
| **Tier 4: Build & Type Safety** | TypeScript compiler & Vite build | **PASS (Clean build)** | 1,588 modules compiled with 0 type errors. |
| **Tier 5: Infrastructure & Production Deployment** | Live PostgreSQL, Reverse Proxy, Native Backups | **Deployment Requirement** | Operational tasks executed on target staging/production infra. |

---

## 5. Independent QA & Product Owner Release Recommendation

### **Recommendation: CONDITIONAL GO**

#### Rationale
- **Empirical Evidence of Code Readiness:**
  - 100% of the 124 backend Pytest tests passed cleanly in automated regression (`124 passed in ~8s`).
  - All 12 Playwright browser journeys completed without error with visual screenshot proof saved to the release artifact repository.
  - All 32 negative security and hardening tests passed, verifying complete mitigation of:
    - Ownership hijacking and conflicting subject reassignment during bootstrap.
    - Legacy email authentication bypasses and account spoofing in production.
    - CSRF and cross-origin state mutation attempts.
    - Time-of-Check to Time-of-Use (TOCTOU) DNS rebinding attacks against internal network endpoints.
    - Accidental schema modifications during CLI utility module imports.
  - Frontend production build (`npm run build`) succeeded with zero TypeScript compiler errors.
- **Conditions for Production Rollout:**
  1. **PostgreSQL 14+ Instance:** Staging/Production must connect to a PostgreSQL instance with `alembic upgrade head` executed.
  2. **Authenticating Reverse Proxy:** Reverse proxy must sanitize upstream headers, inject `X-PRP-Proxy-Secret`, and protect the network boundary.
  3. **Verified Owner Bootstrap:** Initial deployment must execute `scripts/bootstrap_prod.py` with the provider-issued subject ID.
  4. **Production Backup Validation:** Production operations team must verify `pg_dump` and `pg_restore` on the live database host.
