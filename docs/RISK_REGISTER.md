# PRP — Living Risk Register

**Status:** Active (Post-`STAB-01` Platform Integrity Release)  
**Last Updated:** 2026-12-06  
**Scope:** Tracks active and residual operational, security, privacy, data-integrity, and product risks that require ongoing monitoring or future mitigation. Resolved `STAB-01` defects are archived in `archive/stabilization/01_FINDINGS_REGISTER.md`.

---

## Risk Matrix Summary

| ID | Category | Risk | L | I | Severity | Status | Review Trigger |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **RSK-001** | Operational | Production topology (`OPS-GATE-01`) not yet validated under live Proxmox + Caddy + Authentik traffic | Med | High | **High** | Open | First production deployment |
| **RSK-002** | Privacy / Product | Shared-Space `events` readable by all Space members; private Economy/Nutrition data would leak if added prematurely | Low | High | **Medium** | Mitigated by gate | Grooming `EPIC 6` (`PRP-CAP-035`) |
| **RSK-003** | Privacy / Ops | Erased PII persists in `.dump` / media backups for `BACKUP_RETENTION_DAYS` (14d), and shared free-text/photos are not auto-scrubbed | Med | Med | **Medium** | Accepted / Documented | Formal DSAR or multi-family hosting |
| **RSK-004** | Data / Migrations | Destructive in-place downgrade past `013`/`015` is unsupported (fails closed); operator error without pre-upgrade backup could block rollback | Low | High | **Medium** | Mitigated | Any major Alembic migration |
| **RSK-005** | Security / Ops | Reverse-proxy misconfiguration (leaked `X-PRP-Proxy-Secret`, exposed port 8000, or unstripped client headers) breaks proxy-auth trust boundary | Low | Critical | **High** | Mitigated | Caddy/Authentik config changes |
| **RSK-006** | Security / Integrations | Misconfiguring `PRP_ALLOW_PRIVATE_HA=1` or overly broad `PRP_HA_TRUSTED_ENDPOINTS` exposes internal LAN services to Space `OWNER` SSRF | Low | High | **Medium** | Mitigated | Enabling Home Assistant import |
| **RSK-007** | Product / UX | Household maintenance friction (`> 10 min/week`) causes inventory/food data to go stale and erodes trust | Med | High | **High** | Open (Dogfooding) | Discovery Gates 1 & 2 (Day 14) |
| **RSK-008** | Product / Safety | Users misinterpreting unverified food/recipe allergen metadata as "safe" | Low | Critical | **Medium** | Mitigated in code | Any Food/Recipe UI or import change |
| **RSK-009** | Reliability / UX | Offline shopping queue (`localStorage`) can replay stale mutations or diverge across multiple devices offline simultaneously | Low | Low | **Low** | Accepted | Multi-user shopping dogfooding |
| **RSK-010** | Performance / UX | Main frontend JS bundle (`~563 kB` uncompressed / `~137 kB` gzip) triggers Vite chunk warning; may slow older mobile devices | Low | Low | **Low** | Monitoring | Adding `EPIC 6` frontend modules |
| **RSK-011** | Architecture | Premature abstraction into a generalized integration framework (`ADR-0001`) or rigid slot engine (`ADR-0002`) increases complexity without proven need | Med | Med | **Medium** | Mitigated by ADRs | Grooming external integrations |
| **RSK-012** | Identity / Ops | No self-service identity recovery workflow for deliberately unlinked or erased profiles (`OD-18` intentional safeguard) | Low | Low | **Low** | Accepted | Multi-user operational feedback |

---

## Detailed Risk Entries & Mitigations

### RSK-001 — Live Production Topology Unvalidated (`OPS-GATE-01`)
- **Context:** Automated tests verify SQLite, PostgreSQL 16 (CI), Docker builds, and backup/restore scripts, but the full Proxmox LXC + Caddy + Authentik production stack has not yet completed live acceptance.
- **Current Controls:** Production fail-fast guards (`APP_ENV=production` forbids SQLite, debug mode, dev auth, wildcard origins, and legacy UUID/email fallbacks); automated PG16 CI migration and `verify_restore.sh` checks.
- **Next Action:** Complete `OPS-GATE-01` checklist in [Production Deployment Runbook](PRODUCTION_DEPLOYMENT_RUNBOOK.md) including a live disposable restore test.

### RSK-002 — Shared-Space Event Visibility Before Economy / Nutrition (`PRP-CAP-035`)
- **Context:** `GET /api/spaces/<id>/events` currently returns all Space events to any member with `space:read`.
- **Current Controls:** No private financial or personal nutrition domains exist yet; `BACKLOG.md` hard-gates `EPIC 6` (`PRP-CAP-036`) and `EPIC 7` (`PRP-CAP-037`) on `PRP-CAP-035` (`visibility = SPACE | PRIVATE`).

### RSK-003 — Backup Retention & Shared Free-Text vs. Formal Erasure
- **Context:** Append-only `events` and `reward_ledger` are never rewritten, backups retain snapshots for 14 days (`BACKUP_RETENTION_DAYS`), and household notes/photos may mention other people.
- **Current Controls:** New ledger writes emit zero person-PII (`DEC-005`); `MemberProfile` erasure scrubs profile PII and resolves history as `"Former member"`; [Privacy & Retention Runbook](PRIVACY_AND_RETENTION_RUNBOOK.md) documents retention boundaries and post-restore re-erasure duties.

### RSK-004 — Irreversible Rollback Past Migrations `013` / `015`
- **Context:** Once passive reward rows, revoked memberships, or multi-provider accounts exist, downgrading to pre-`015` legacy `users` schema would lose data or re-grant revoked access.
- **Current Controls:** `013` and `015` `downgrade()` fail closed (`RuntimeError`); `scripts/backup_db.sh` fails closed if media directory is missing (`BACKUP_MEDIA_REQUIRED=1`); [Production Deployment Runbook](PRODUCTION_DEPLOYMENT_RUNBOOK.md) defines the `OD-13` stop-app → backup → preflight-audit → migrate procedure.

### RSK-005 — Reverse Proxy Trust Boundary Misconfiguration
- **Context:** PRP delegates authentication to Authentik + Caddy via `X-PRP-Proxy-Secret` and `Remote-Subject` / `X-Authentik-Uid`.
- **Current Controls:** [Caddyfile.example](../deploy/Caddyfile.example) strips client-supplied identity headers and sets HSTS/CSP; `docker-compose.prod.yml` binds internal DB network only. Operators must firewall port `8000` so only Caddy can reach `prp-app`.

### RSK-006 — Home Assistant SSRF & Private Network Exposure
- **Context:** Optional HA import connects from `prp-app` to a user-provided URL.
- **Current Controls:** Global `HA_URL`/`HA_TOKEN` env fallbacks removed (`DEC-007`); loopback, link-local, CGNAT, and non-global IPs blocked by default with DNS-rebinding-safe connection pools, `trust_env = False`, and 10 MiB response cap. Operators should prefer explicit `PRP_HA_TRUSTED_ENDPOINTS` over `PRP_ALLOW_PRIVATE_HA=1`.

### RSK-007 — Household Maintenance Friction (Adoption Risk)
- **Context:** If keeping inventory, food lots, or tasks updated takes more than ~10 minutes/week, users abandon the tool.
- **Current Controls:** `P1`–`P3` Quick Capture, precision levels (`AVAILABLE_ONLY`, `ESTIMATED`), 1-tap stock confirmation, and 1-click shopping trip receipt.
- **Next Action:** Measure actual maintenance time and Day-7 accuracy during Discovery Gates 1 & 2.

### RSK-008 — Food Allergen Misinterpretation
- **Context:** Users with food allergies could be harmed if missing allergen data were displayed as "allergen-free".
- **Current Controls:** Hard invariant enforced in backend & frontend: missing or unverified allergen metadata always resolves to `UNKNOWN` and is excluded by default when filtering allergens. Covered by regression tests.

### RSK-009 — Offline Shopping Queue Divergence
- **Context:** `ProcurementView` buffers offline quick-adds in browser `localStorage` and replays them on reconnect.
- **Current Controls:** Replay is best-effort per item; procurement receipt uses atomic conditional updates to prevent duplicate inventory lots.

### RSK-010 — Frontend Main Bundle Size
- **Context:** `FoodView`, `TaskBoardView`, `ProcurementView`, and `ActivityFeed` are lazy-loaded, while the core shell chunk is `~563 kB` (`~137 kB` gzip).
- **Next Action:** Add `manualChunks` splitting (e.g., `vendor-react`, `vendor-icons`) in `frontend/vite.config.ts` if mobile TTI degrades or before adding `EPIC 6` views.

### RSK-011 — Premature Architecture Expansion
- **Context:** Building generic plugin/integration frameworks or rigid 3D slot engines too early slows delivery and breaks `P1` simplicity.
- **Current Controls:** Explicitly gated by [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md) and [ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md).

### RSK-012 — No Self-Service Identity Recovery After Unlink/Erasure
- **Context:** `OD-18` intentionally blocks re-linking a membership to a different profile or reactivating a membership whose original profile was erased.
- **Current Controls:** Prevents silent misattribution of historical events and rewards; admins can invite a fresh membership if a user returns with a new account.
