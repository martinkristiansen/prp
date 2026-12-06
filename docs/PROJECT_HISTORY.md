# PRP — Project History & Architectural Thread

**Purpose:** A concise thread of how PRP evolved from a single-purpose inventory tool into a multi-user, modular household resource platform — capturing *why* key boundaries exist so future epics build on them instead of fighting them.

> Completed implementation specs, early release notes, and full audit registers live in `archive/`. For active technical rules, see [Architecture & Contracts](ARCHITECTURE_AND_CONTRACTS.md).

---

## Evolution Timeline

| Phase | Milestone | Schema | What Changed & Why It Matters Going Forward |
| --- | --- | --- | --- |
| **1. Inventory MVP** | *Find My Stuff* (`v0.1.0` baseline) | `001`–`003` | Established core invariants that still govern the entire platform: `SpaceScopedMixin` multi-tenant isolation, nested `Container` hierarchy with cycle prevention, `Item` Quick Capture (`P1`), append-only `events` with PostgreSQL triggers, and proxy auth (`Remote-User` + `X-PRP-Proxy-Secret`). |
| **2. Tasks & Knowledge** | *Tasks, KCS, Chaining & Rewards* (`Sprint 2`) | `004` | Added `TaskDefinition`, `TaskInstance`, KCS checklists/pitfalls, `FIXED`/`FLOATING`/`TRIGGER` recurrence, DAG-validated follow-up chains, consumable deductions, and append-only `RewardLedger`. Established bidirectional inventory ↔ task context links. |
| **3. Procurement & Units** | *EPIC 3: Acquisition & Restock* + *Sprint 3* | `005`–`006` | Extracted shared `inventory_service` and `unit_service` (`Decimal` precision, mass/volume/count conversions), added `ShoppingTrip` / `ProcurementItem` with 1-click receipt and automatic low-stock restock suggestions, plus `ItemTemplate` blueprints and guided placement (`Plasser i` / `Vis alt`). |
| **4. Food & Recipes** | *EPIC 4 & 5: Food, FEFO & Meal Planning* | `007`–`008` | Extended `Item` with `domain` (`ASSET \| CONSUMABLE \| FOOD`) and `precision_level` rather than building a parallel inventory silo. Added multi-lot FEFO consumption, food waste tracking, proactive `lifecycle_service` alerts, standalone `Recipe` / `MealPlanEntry` (not a subtype of `TaskDefinition`), and the **hard allergen safety invariant** (`UNKNOWN` is never treated as safe). |
| **5. UX Consolidation** | *EPIC UX-1 & UX-2* | `009` | Responded to early tester feedback ("too busy", "hard to learn with pre-seeded demo data"): introduced calm `TodayView`, bilingual `NO`/`EN` UI, `SpaceSwitcher` with empty start-from-scratch Spaces, mobile bottom sheets, `MediaAttachment` (WebP + EXIF/GPS stripping), and subtle/hideable Data Quality Quests. |
| **6. Modular Monolith** | *Technical Modularization Phases 1–5* ([ADR-0003](adr/ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md)) | `010` | Kept PRP a modular monolith while eliminating god-files. Added per-Space `space_modules` toggles (`inventory`, `tasks`, `procurement`, `food`, `integrations`), `StorageBackend` abstraction, domain-split ORM/schema/service/frontend packages, and strict `integrations` isolation for Home Assistant ([ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)). |
| **7. People Foundations** | *Increments 1–3* ([ADR-0004](adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md)) | `011`–`015` | Replaced the conflated legacy `users` table with three separate entities: `UserAccount` (instance login), `SpaceMembership` (Space RBAC), and `MemberProfile` (household participant — passive residents & temporary guests). Promoted `people` to a core platform module, installed DB-level append-only triggers on `reward_ledger`, enforced `OD-18` relinking provenance, and dropped `users` in `015`. |
| **8. Platform Integrity** | *EPIC STAB-01 Stabilization Release* | `016` | Independent security, concurrency, and data-integrity audit remediating **38 findings** (5 P0, 18 P1, 14 P2, 1 P3) and 9 architectural decisions (`DEC-001`–`DEC-009`). Added authoritative `SpaceMembership.access_expires_at`, closed guest-bypass & SSRF/credential-exfiltration vectors, hardened PG16 row-level locking (`FOR UPDATE OF space_memberships`, atomic conditional `UPDATE`s), scrubbed free-text PII from new ledger writes, aligned frontend passive-profile workflows, added Vitest, pinned dependencies/Docker images, and hardened backup/restore scripts. |
| **9. Shared `ImagePicker`** | *Representative Image Search (`PRP-CAP-040`)* | `017` | Unified camera, file upload, and optional server-side representative image search (`wikimedia` / `brave`) into a shared `ImagePicker` across Inventory, Containers, Food, Recipes, and Tasks (`task_definition_id`). Added independent strict public-egress SSRF client (`outbound_http.py`), HMAC-signed `space_id`-bound candidate tokens, proxied previews, `ACTUAL_PHOTO` vs. `REPRESENTATIVE` distinction with provenance/licensing metadata, and `+3`/`+1` `MEDIA_ADDED` `RewardLedger` points. |

---

## Key Design Constraints Carrying Forward

Future epics (starting with `PRP-CAP-035` Private Events and `EPIC 6` Economy Foundations) must respect these hard-won constraints:

1. **Stay a Modular Monolith:** Do not introduce microservices, message buses, or plugin frameworks. Use in-process transactional services and synchronous lifecycle hooks (`ProfileLifecycleHook`).
2. **Preserve `P1`–`P4` Friction Limits:** Every new workflow must support 1-field Quick Capture and progressive enrichment; never force upfront data entry before the tool becomes useful.
3. **Never Re-Conflate Identity, Access, and Participation:** Login belongs to `UserAccount`, Space access & guest expiration belong to `SpaceMembership`, and daily household participation/rewards belong to `MemberProfile`.
4. **Never Write User Free Text or PII into Append-Only Tables:** `events` and `reward_ledger` are protected by PostgreSQL `UPDATE`/`DELETE`/`TRUNCATE` triggers. Emit pseudonymous UUIDs and structured codes only.
5. **Private Data Requires `PRP-CAP-035` First:** Today, `GET /api/spaces/<id>/events` is readable by all Space members with `space:read`. Do not store private financial or personal nutrition data in `events` until `visibility` (`SPACE | PRIVATE`) is implemented.
6. **Backup-and-Restore Is the Rollback Strategy Past `013`/`015`:** Migrations `013` and `015` fail closed on downgrade when passive rewards or lifecycle states exist. Always run a verified `.dump` backup before major upgrades.
7. **Always Verify Concurrency & Locks on PostgreSQL 16:** SQLite does not execute `FOR UPDATE` or multi-connection contention. Any new locking path must be tested in PG16 CI (`tests/test_concurrency_pg.py`), and `SpaceMembership` queries must use `.with_for_update(of=SpaceMembership)` due to its nullable joined `user_account` relationship.
