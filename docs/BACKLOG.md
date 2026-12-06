# PRP — Product Backlog & Epic Grooming Guide

**Status:** Active Groomed Backlog (`v0.1.0` + `STAB-01` Platform Integrity baseline complete)  
**Last Updated:** 2026-12-06  
**References:** [Product Vision & Principles](PRODUCT_VISION_AND_PRINCIPLES.md) (`P1`–`P4`) · [Extended Vision: Food & Economy](EXTENDED_PRODUCT_VISION_FOOD_AND_ECONOMY.md) · [Future Vision: The Learning Household](FUTURE_VISION_THE_LEARNING_HOUSEHOLD.md) · [Project History](PROJECT_HISTORY.md) · [Risk Register](RISK_REGISTER.md) · [Architecture & Contracts](ARCHITECTURE_AND_CONTRACTS.md)

---

## 1. Current Baseline (Delivered in Code)

The following platform capabilities are already implemented and covered by automated tests (`293` backend/PG16 tests, Vitest frontend unit tests, and Playwright E2E smoke suite — see [Project History](PROJECT_HISTORY.md)):

- **Core Platform:** Multi-Space isolation, 3-entity identity (`UserAccount`, `SpaceMembership`, `MemberProfile`), passive residents & temporary guests, per-Space module toggles (`space_modules`), self-service JSON export/erasure & account deletion, bilingual `NO`/`EN` UI, `TodayView` + start-from-scratch onboarding.
- **Inventory & Media:** Nested containers, `ASSET`/`CONSUMABLE`/`FOOD` domains, Quick Capture, Batch Paste, `ItemTemplate`, guided placement, lifecycle statuses, EXIF/GPS-stripped WebP photo capture & lightbox, and shared `ImagePicker` (`PRP-CAP-040`, `017_media_image_picker`: camera, file upload & optional server-side representative image search via Wikimedia Commons / Brave Search with SSRF-safe signed-token import, provenance/licensing metadata, `ACTUAL_PHOTO` vs. `REPRESENTATIVE` distinction, `+3`/`+1` `RewardLedger` points, and Tasks support).
- **Tasks & Knowledge:** Quick Task Capture, KCS checklists/pitfalls, `FIXED`/`FLOATING`/`TRIGGER` recurrence, DAG-validated task chaining, FEFO resource deductions, `DIRECT`/`ROUND_ROBIN`/`BOUNTY_POOL`, append-only `RewardLedger`, and hideable Data Quality Quests.
- **Procurement & Food:** Mobile-first shopping list with offline queue, 1-click trip completion, idempotent low-stock restock suggestions, multi-lot FEFO food tracking, precision levels, food waste logging, proactive lifecycle alerts, standalone `Recipe` + `MealPlanEntry` with hard allergen safety (`UNKNOWN` ≠ safe).
- **Platform Hardening (`STAB-01`):** Authoritative guest expiration, SSRF/credential isolation, PG16 row-level locking, ledger PII scrubbing, pinned dependencies/Docker images, and hardened backup/restore verification.

---

## 2. Active Operational & Discovery Gates (Running in Parallel)

Before committing to major new domain expansions (`EPIC 6` Economy Foundations or external integrations), validate the current platform in real household use:

| Gate | Scope | Success / Falsification Criteria |
| --- | --- | --- |
| **`OPS-GATE-01`** | Live Proxmox LXC + PostgreSQL 16 + Caddy + Authentik deployment | Stack boots cleanly, Authentik forward-auth resolves `OWNER`, daily `prp-backup` `.dump` + media archive passes `scripts/verify_restore.sh` on a disposable DB. |
| **Discovery Gate 1** | 14-day household dogfooding of Inventory, Tasks & Procurement (`SC-01`, `SC-05`, `SC-06`) | Weekly maintenance time `<= 10 min/week`; shopping list & 1-click trip receipt genuinely reduce duplicate effort without manual friction. |
| **Discovery Gate 2** | 14-day household dogfooding of Food, Recipes, Meal Plan & Mobile UX (`SC-06`) | Inventory accuracy `>= 60%` after Day 7; *From Inventory to Dinner* flow works cleanly on mobile (`390px`) without allergen ambiguity. |

---

## 3. Priority Status Legend

- **`NEXT (Gate / Commitment Candidate)`** — Recommended next focus; refine to `DoR >= 6/8` before starting implementation.
- **`LATER (Explore / Parked)`** — Valuable direction preserved without sprint commitment; gated on Discovery or ADRs.
- **`DEPENDENT`** — Blocked on external access, privacy contracts, third-party terms, or prerequisite capabilities.

---

## 4. Groomed Candidate Backlog

Sorted `#1`–`#20` by recommended priority and architectural dependency order:

| # | ID | Candidate | Desired User Outcome | Phase | DoR | Key Unknowns / Prerequisites |
| --- | --- | --- | --- | --- | --- | --- |
| **1** | **PRP-CAP-035** | **Private Event Visibility & Shared-Space Privacy** | Support `visibility` (`SPACE \| PRIVATE`) and `owner_account_id` / `owner_membership_id` on `Event` and `ActivityFeed` so private economy or nutrition events never leak to other Space members. | **`NEXT (Gate before EPIC 6)`** | 4/8 | Prerequisite for `EPIC 6` and `EPIC 7`. Must preserve `space_id` isolation and append-only `events` triggers. |
| **2** | **PRP-CAP-036** | **Economy Foundations: Commitments, Asset TCO & Acquisition Planning (`EPIC 6`)** | Track recurring commitments, asset TCO, acquisition planning, and manually confirmed balance snapshots without bank integrations. | **`NEXT (EPIC 6)`** | 2/8 | Requires `PRP-CAP-035`, exact `Decimal` + explicit `currency`, timestamped balance snapshots (no false precision), zero double-counting of transfers, strict separation from `RewardLedger`. |
| **3** | **PRP-CAP-024B** | **Local PDF Manuals & Document Uploads** | Upload PDF datasheets, warranties, and receipts directly to PRP rather than linking external URLs only. | **`NEXT`** | 3/8 | High synergy with `MediaAttachment` & `StorageBackend`: extend with `media_kind="DOCUMENT"`, strict PDF MIME/magic-byte validation, and `Content-Disposition: attachment` / sandboxed serving. |
| **4** | **PPL-INC-4** | **Meal Plan Participant Attribution (`ADR-0004` Inc 4)** | Optionally tag which household `MemberProfile`s are attending a `MealPlanEntry` (supporting dynamic headcount / dietary filtering). | **`LATER`** | 2/8 | Deferred from `ADR-0004` D7. Must reconcile with integer `MealPlanEntry.servings` without adding friction to 1-click meal planning (`P1`). |
| **5** | **PRP-CAP-038** | **Alarms, Push Notifications & Timed Reminders** | Optional mobile/desktop alerts for time-critical task chains (e.g., laundry ready), meal prep, and critical expiry dates. | **`LATER (Post-UX Gate)`** | 2/8 | Deferred until 14-day dogfooding validates baseline calm UX without notification fatigue. |
| **6** | **PRP-CAP-039** | **Calendar Integration (`iCal` / `CalDAV`)** | Export or sync fixed tasks, service deadlines, and meal plans into users' existing calendars (`P4`). | **`DEPENDENT (Post-UX Gate)`** | 2/8 | Start with read-only, revocable token-protected `iCal` feed before considering two-way sync ([ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)). |
| **7** | **PRP-CAP-017** | **Home Assistant — Targeted Enhancements** | Extend existing HA importer if real homelab usage demands selective area import, device status, or event-driven `TRIGGER` tasks. | **`LATER`** | 3/8 | Only expand on concrete homelab need; keep isolated behind `integrations` module. |
| **8** | **PRP-CAP-015** | **Duplicate Control & Source Provenance** | Prevent double-imports and enable correcting source errors across receipts, orders, and APIs. | **`DEPENDENT (Gate before imports)`** | 2/8 | Required before any file/receipt/store import (`PRP-CAP-008`–`011`). |
| **9** | **PRP-CAP-008** | **Receipt / CSV Import (Observation Staging)** | Turn uploaded CSV/PDF/image receipts into staged purchase observations with preview before committing to inventory. | **`LATER`** | 3/8 | Requires `PRP-CAP-015` and clear boundary between *imported observation* and *confirmed container placement*. |
| **10** | **PRP-CAP-012** | **Order & Delivery Lifecycle** | Distinguish planned, ordered, paid, delivered, and stocked states for multi-step online orders. | **`LATER`** | 2/8 | Needs idempotent line-item matching and clean event boundaries. |
| **11** | **PRP-CAP-037** | **Intelligent Planning, Nutrition Profiles & Scenarios (`EPIC 7`)** | Private nutrition profiles, optional CSP meal planning, cost optimization, and isolated financial scenarios. | **`LATER (EPIC 7)`** | 1/8 | Requires `PRP-CAP-033`–`036` validated in use; scenarios must never mutate live state. |
| **12** | **PRP-CAP-003** | **Shape + Relative Size (`SC-04`)** | Approximate spatial size without millimeter measuring. | **`LATER`** | 2/8 | Validate whether 3x3 shape + reference slider is accurate enough for fit estimation. |
| **13** | **PRP-CAP-004** | **Physical Reference Objects** | Recognizable size anchors and estimated dimensions. | **`LATER`** | 2/8 | Source licensing and clear *estimated* vs. *measured* distinction (`P1`). |
| **14** | **PRP-CAP-019** | **Unified `Entity` Blueprint & Rigid Slot Mounting (`ADR-0002`)** | Model technical racks/mounts (`OCCUPIES_SLOT`), effective dimensions, and rigid containment. | **`LATER (ADR-0002)`** | 2/8 | Gated on [ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md): must preserve `P1` unmeasured fallback, `space_id` isolation, and migration strategy. |
| **15** | **PRP-CAP-006** | **Barcode Scanning (Mobile Camera)** | Scan items in store or storage to check stock or check off shopping items. | **`LATER`** | 2/8 | Evaluate value vs. extra scanning friction on mobile. |
| **16** | **PRP-CAP-007** | **Product Catalog Lookup (EAN/GTIN)** | Auto-fill product name, size, and category from barcode. | **`DEPENDENT`** | 1/8 | Data coverage, licensing, provenance, and uncertainty handling. |
| **17** | **PRP-CAP-009** | **Email Receipts** | Capture order confirmations via user-initiated forwarding. | **`DEPENDENT`** | 1/8 | Consent, email security, parsing reliability, and `PRP-CAP-015`. |
| **18** | **PRP-CAP-010** | **Oda Order Integration** | Reuse grocery order line items and delivery status. | **`DEPENDENT`** | 1/8 | Requires documented, authorized user access; avoid fragile unofficial scraping. |
| **19** | **PRP-CAP-011** | **REMA / Coop Receipt Import** | Reuse digital grocery history. | **`DEPENDENT`** | 1/8 | Export/API rights, format stability, and terms of service. |
| **20** | **PRP-CAP-016** | **General Integration Framework (`ADR-0001`)** | Standardized adapter layer for multiple external providers. | **`LATER (ADR-0001)`** | 1/8 | Deferred per [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md) until at least two real integrations prove common contracts. |

### 4.1 Story Specification: `PRP-CAP-040` — Representative Image Search & Shared `ImagePicker` *(DONE — Delivered in Code)*

- **ID:** `PRP-CAP-040`
- **Status / Phase:** `DONE` *(Delivered in code — 2026-12-06; Alembic `017_media_image_picker`, `tests/test_image_picker.py`, `frontend/src/test/ImagePicker.test.tsx`)*
- **DoR:** `8/8` *(Implemented and verified)*
- **Foundation / Related:** Extends `PRP-CAP-023B` (`MediaAttachment`, `app/services/media_service.py`, `app/core/storage.py`, `MediaCaptureControl.tsx`); adheres to `P1`–`P4`, `UX-1`–`UX-4`, [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md), and [ADR-0003](adr/ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md).

#### User Story
> As a PRP user, I want to search for an image based on the name of the object I am creating or editing, so that I can add a representative image without taking a photograph or finding and downloading an image manually.

#### Functional Requirements
1. Provide camera, file upload, and image search through a shared `ImagePicker` component.
2. Automatically initialize image search using the current entity title.
3. Allow the user to modify the search query.
4. Display selectable image search results.
5. Require explicit confirmation before associating an image with an entity.
6. Preserve existing image associations when an entity is renamed.
7. Distinguish actual photographs from representative images.
8. Preserve source and licensing metadata where available.
9. Support reuse across Inventory, Containers, Food, Recipes, Tasks, and other appropriate domains.

#### Architectural Requirements
1. Reuse the existing Media Service (`app/services/media_service.py`) and `StorageBackend` (`app/core/storage.py`).
2. Abstract the external image search provider.
3. Store API credentials server-side.
4. Make external image search optional and configurable.
5. Validate imported images and prevent unsafe remote resource requests.
6. Preserve existing Space isolation and authorization boundaries.
7. Do not transmit entity titles externally until the user initiates image search.

#### Non-Goals
- Automatic product identification.
- Reverse image search.
- AI-generated images.
- Automatic replacement of existing images.
- Facial recognition.
- A comprehensive third-party integration framework (consistent with [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)).

#### Success Criteria
- Users can add a suitable representative image without leaving the resource capture workflow or manually managing image files.

#### Grooming & Codebase Alignment Notes (To Reach DoR >= 6/8)
- **Data model (`app/models/media.py` & Alembic):** `MediaAttachment` currently supports `item_id` (covering Inventory and Food), `container_id`, and `recipe_id`. Extending to Tasks (`TaskDefinition` / `TaskInstance`) and storing `ACTUAL_PHOTO` vs. `REPRESENTATIVE` classification plus source/attribution/license metadata will require an Alembic migration with zero drift (`alembic check`) and preserved `space_id` scoping.
- **Security & SSRF (`STAB-01` / `RSK-006`):** Server-side image downloads must enforce public-IP-only egress, DNS-rebinding protection, redirect validation, `trust_env = False`, timeouts, and byte/pixel limits before passing bytes through `media_service` Pillow validation, EXIF/GPS/XMP/ICC stripping, and WebP transcoding.
- **Privacy & Events (`ADR-0003`):** Search queries must never be transmitted to external providers automatically on typing or modal open — only when the user explicitly initiates image search. Emitted `events` must remain append-only and free of credentials or person-PII.
- **Frontend UX (`UX-1`–`UX-4`):** Evolve or wrap `frontend/src/components/MediaCaptureControl.tsx` into the shared `ImagePicker` (supporting both pre-creation queued selection and live entity editing) while maintaining 1-field Quick Capture, `Escape` dismissal, double-submit guards, and bilingual `NO`/`EN` translations.
- **Provider selection & configuration:** Choose the initial optional provider(s), define server-side environment configuration (disabled cleanly when unconfigured), and confirm attribution/licensing display requirements.

---

## 5. Feature Request Intake & Inbox

When adding new ideas before the next grooming session, capture:
1. **Title / Summary:** What do you want to accomplish?
2. **User Context:** Where does the need happen (storage room on mobile, kitchen, desk, grocery store)?
3. **Value vs. Friction (`P1`–`P4`):** What decision/action gets easier, and what ongoing maintenance cost does it add?
4. **Initial Priority:** `NEXT`, `LATER`, or `DEPENDENT`.

### Inbox
- **[FR-06]:** *(Add new feature requests here for the next grooming session...)*

---

## 6. Definition of Ready (DoR) — Checklist Before Committing an Epic

A candidate should meet at least `6/8` criteria (including #5 and #7) before implementation starts:

1. Concrete user problem and a falsifiable hypothesis.
2. Expected value vs. ongoing maintenance friction documented (`P1` / `P3`).
3. Data owner, source, quality, permissions, and uncertainty analyzed.
4. Clear domain boundary between *external observation* and *authorized state change* (`P2`).
5. Impact on `space_id` isolation, 3-entity identity (`ADR-0004`), RBAC, and append-only `events`/`reward_ledger` PII rules verified.
6. Testable acceptance criteria (including PG16 concurrency impact if shared state is mutated).
7. UX parity (`UX-1`–`UX-4` in [`.antigravity/rules.md`](../.antigravity/rules.md)): Quick Capture, dual edit affordance (double-click + Edit button), `Escape` close, double-submit guard.
8. Explicitly prioritized in grooming — *listed in backlog does not mean committed*.
