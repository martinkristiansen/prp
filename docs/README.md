# Personal Resource Planner (PRP) — Documentation Hub

Welcome to the PRP living documentation suite. This index is structured for both GitHub and Obsidian browsing: active documents live at the top level of `docs/`, permanent architectural decisions live in `docs/adr/`, and completed specs, release baselines, and audit logs are preserved under `docs/archive/`.

---

## Start Here

| Document | Purpose | Audience |
| --- | --- | --- |
| [Installation & User Guide](INSTALLATION_AND_USER_GUIDE.md) | Local quickstart, self-hosted setup summary, and module-by-module user walkthrough | End users, household admins, new contributors |
| [Product Vision & Principles](PRODUCT_VISION_AND_PRINCIPLES.md) | Core product principles (`P1`–`P4`) and design philosophy | Product Owner, engineers, AI agents |
| [Extended Vision: Food & Economy](EXTENDED_PRODUCT_VISION_FOOD_AND_ECONOMY.md) | Cross-domain product direction across Assets, Tasks, Food, and Economy (`EPIC 6`–`7`) | Product Owner, architects |
| [Future Vision: The Learning Household](FUTURE_VISION_THE_LEARNING_HOUSEHOLD.md) | Exploratory long-term vision (*Manage → Develop → Learn*): progression, cognitive accessibility, Recovery by Design, and double-loop learning *(Draft)* | Product Owner, designers, architects |

## Living Planning & Governance

| Document | Purpose |
| --- | --- |
| [Backlog](BACKLOG.md) | Groomed candidate backlog (`#1`–`#20`), active Discovery Gates, Feature Request inbox, and Definition of Ready |
| [Risk Register](RISK_REGISTER.md) | Active operational, security, privacy, migration, and product risks (`RSK-001`–`RSK-012`) |
| [Project History](PROJECT_HISTORY.md) | Concise narrative thread of milestones delivered so far and the constraints they establish for future epics |

## Architecture & Operations

| Document | Purpose |
| --- | --- |
| [Architecture & Contracts](ARCHITECTURE_AND_CONTRACTS.md) | Living technical contracts: 3-entity identity, authorization matrix, concurrency/lock rules, ledger privacy, and rollback boundaries |
| [Production Deployment Runbook](PRODUCTION_DEPLOYMENT_RUNBOOK.md) | Day-1/Day-2 Proxmox LXC + Docker Compose + Caddy + Authentik deployment, `OD-13` migrations, and backup/restore |
| [Privacy & Retention Runbook](PRIVACY_AND_RETENTION_RUNBOOK.md) | Self-service JSON export vs. formal GDPR DSAR, profile/account erasure, and 14-day backup retention boundaries |

## Architecture Decision Records (`adr/`)

Permanent decision trail explaining *why* PRP is built the way it is:

- [ADR-0001: Defer General Integration Framework](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)
- [ADR-0002: Stage Slot and Containment Architecture](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md)
- [ADR-0003: Modular Monolith, Space Modules & PII Boundaries](adr/ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md)
- [ADR-0004: Identity, Membership & People Foundations](adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md) *(Implemented + hardened in `STAB-01`)*

## Archive (`archive/`)

Historical working documents retained for traceability (not required reading for day-to-day development):

- `archive/releases/` — Early `v0.1.0` MVP acceptance, release notes, RC baseline, and corrections report.
- `archive/plans/` — Completed task system spec, Technical Modularization Plan (Phases 1–5), and legacy `FUTURE_CAPABILITY_BACKLOG.md`.
- `archive/discovery/member-profile/` — 12-document discovery and review pack for `ADR-0004` (fully implemented in Increments 1–3).
- `archive/stabilization/` — 10-document audit, findings register (38 findings), decision register (`DEC-001`–`DEC-009`), and release readiness log for `EPIC STAB-01` (all remediated and verified).
