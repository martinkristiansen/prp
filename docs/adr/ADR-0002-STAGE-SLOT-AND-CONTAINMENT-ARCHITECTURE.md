# ADR-0002 — Stage Unified Slot & Containment Architecture Behind Progressive Enrichment

- **Status:** Accepted (Backlog Grooming Decision)
- **Date:** 2026-11-02
- **Decision owners:** PRP Product Owner / Maintainers
- **Baseline:** `v0.1.0-rc.1` + `PRP-CAP-001` (Quick Capture) + `PRP-OPS-001` (Production Deployment Artifacts)
- **Reference Specification Evaluated:** `MVP Slot & Containment Architecture Specification: Architectural Reference & Feature Comparison Baseline` (`PRP-CAP-019`)

---

## 1. Context

An architectural specification (*MVP Slot & Containment Architecture Specification*) was proposed to evolve PRP into a full physical digital twin engine inspired by spatial gaming inventories (*Escape from Tarkov*), translated into non-gamer enterprise terminology (*"Plasser i"* for volumetric `CONTAINS` storage vs. *"Monter i"* for rigid `OCCUPIES_SLOT` hardware mounting).

The specification proposes:
1. **Eliminating the `Container` and `Item` tables entirely**, replacing them with a unified `Entity` table and a mandatory `EntityType` blueprint table.
2. **Enforcing physical dimensions (`mm`), mass (`g`), and internal volume ($\text{mm}^3$)** via `EntityType` defaults and `Entity` overrides.
3. **Introducing multi-modal containment join tables:** `EntityContainment` (`CONTAINS`) and `SlotOccupancy` (`OCCUPIES_SLOT`) backed by `SlotType` and `EntityTypeSlotDefinition`.
4. **Executing a deterministic fail-fast constraint engine** returning standardized error codes (`ERR_SELF_CONTAINMENT`, `ERR_CIRCULAR_CONTAINMENT`, `ERR_SLOT_CAPACITY_EXCEEDED`, `ERR_SLOT_TYPE_MISMATCH`, etc.).
5. **Providing a dual-UX frontend** with Norwegian/English terminology (*"Plasser i"*, *"Monter i"*, *"Passer ikke"*) and a *"Vis alt"* ("Show All") override mode rendering incompatible destinations at 30% opacity with explanatory tooltips.

---

## 2. Readiness Audit Findings (Why Immediate Execution Is Blocked)

Auditing the specification against the live PRP codebase (`124` passing backend tests, `12` Playwright E2E journeys) and [Product Vision & Principles](../PRODUCT_VISION_AND_PRINCIPLES.md) revealed **four critical blockers**:

1. **Conflict with Product Principle P1 (*"Capture first. Enrich progressively. Ask only what matters."*):**
   - `PRODUCT_VISION_AND_PRINCIPLES.md` explicitly defines requiring shape, dimensions, or category at registration time as an **anti-pattern**.
   - The Slot & Containment specification mandates non-nullable `Entity.entity_type_id`, non-nullable `EntityType.default_width/height/depth/category`, and volumetric capacity checks ($V_{\text{remaining}} \ge V_{\text{effective}}$). Without a default unmeasured blueprint and unconstrained volume fallback, our core Quick Capture workflow (`PRP-CAP-001`) breaks.
2. **Violation of PRP Multi-Tenant Security Invariant #1 (`space_id` Isolation):**
   - Every table in PRP must be scoped by `space_id`. The proposed schemas for `EntityType`, `SlotType`, `EntityTypeSlotDefinition`, `EntityContainment`, and `SlotOccupancy` omit `space_id`.
3. **Internal Schema Gaps & Loss of Existing Inventory Attributes:**
   - The specification's formulas depend on `entity.volumetric_capacity`, which is missing from its own Section 2.1 schema table.
   - Deleting `Container` and `Item` without preserving `code` (unique QR/slug per space), `description`, `quantity`, `unit`, `status`, `tags`, and `metadata` breaks global search, lifecycle tracking, and the Home Assistant importer (`app/services/ha_importer.py`).
4. **High Blast Radius on Verified `v0.1.x` Contracts:**
   - Replacing `containers` and `items` outright invalidates existing REST routes, frontend components, and E2E test suites unless a compatibility layer or phased migration is executed.

---

## 3. Decision

**D1 — Do not execute the unified `Entity` + `SlotOccupancy` database rewrite as an immediate monolithic replacement.** Park the structural schema replacement as **`PRP-CAP-019` (`LATER`)** in [`FUTURE_CAPABILITY_BACKLOG.md`](../FUTURE_CAPABILITY_BACKLOG.md) until its four readiness gates are resolved and near-term local capture/enrichment goals are delivered.

**D2 — Decompose the specification into three progressive, principle-aligned increments:**
1. **Increment 1 (`NOW` — `PRP-CAP-002` & `PRP-CAP-014`): Progressive Enrichment & Lifecycle in Use.**
   - Allow users to progressively enrich existing items with structured attributes (including optional physical dimensions `width_mm`, `height_mm`, `depth_mm`, `mass_g`, brand, model, serial number) and expose all 11 lifecycle statuses (`CONSUMED`, `BORROWED`, `LOST`, `DAMAGED`, `DISPOSED`, `ARCHIVED`, `STORED`) without requiring dimensions at initial capture.
2. **Increment 2 (`NEXT` — `PRP-CAP-013`): Non-Gamer Terminology, Guided Placement & Explainable Errors.**
   - Adopt the specification's high-value UX patterns—normalized Norwegian/English labels (*"Plasser i"*, *"Passer ikke"*), guided target filtering, *"Vis alt"* disabled state with explanatory hover tooltips, and standardized machine-readable API error payloads—on top of our existing `Space` / `Container` / `Item` architecture.
3. **Increment 3 (`LATER` — `PRP-CAP-019`): Unified `Entity`, `EntityType` Blueprints & Rigid `OCCUPIES_SLOT` Mounting.**
   - When real user workflows require engineered slot mounting (e.g., battery bays, server rack slots, modular sensor mounts), execute the unified `Entity` migration with mandatory `space_id` on all tables, a seeded default `"Standard Unmeasured Item"` blueprint (`P1` preservation), explicit `volumetric_capacity` columns (where `NULL` = unconstrained storage), and full preservation of `code`, `quantity`, `unit`, `status`, `tags`, and `metadata`.

---

## 4. Consequences

### Benefits
- Protects the working `v0.1.0-rc.1` baseline and `PRP-CAP-001` Quick Capture workflow from regression.
- Delivers immediate user value from the specification's UX and progressive dimension concepts without a high-risk database rewrite.
- Establishes clear, unambiguous architectural requirements (`space_id` on all tables, `P1` default blueprint fallback, preserved item fields) for when `PRP-CAP-019` is pulled into a future sprint.

### Trade-offs
- Rigid hardware slot mounting (`OCCUPIES_SLOT`) and automatic recursive mass/volume rollups are deferred until `PRP-CAP-019` is scheduled.
