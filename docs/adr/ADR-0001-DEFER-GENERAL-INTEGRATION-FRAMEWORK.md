# ADR-0001 — Defer General Integration Framework; Preserve Source-Independent Resource Operations

- **Status:** Accepted product/architecture direction; implementation details to be validated in the next change set
- **Date:** 2026-10-17
- **Decision owners:** PRP product owner / maintainers
- **Baseline:** `v0.1.0-rc.1` (release candidate; conditional GO pending infrastructure acceptance)
- **Scope:** Post-baseline development; no retrospective changes to the frozen release candidate

## Context

PRP's MVP supports Space-scoped `Container` and `Item` records, location hierarchy, search, RBAC and append-only `Event` records. The current Flask API directly orchestrates validated database writes for item/container CRUD. There is also a **specific, existing Home Assistant import path** (`app/api/integrations.py`, `app/services/ha_importer.py`) with preview, authorization and security controls.

We foresee future acquisition inputs such as shopping lists, barcode scanning, Oda order information, receipts, e-mail messages and external automation. Such inputs must not bypass existing authorization, data validation, invariants or audit rules.

The immediate product objective is **faster local resource capture**, not integration-platform development. Actual API rights, document formats, duplicate patterns and source capabilities are largely unknown. A generalized connector/plugin interface designed now would depend on unvalidated assumptions.

## Decision

**D1 — Do not build a generalized integration framework in the next increment.** Do not implement plugin loaders, provider registries, OAuth account linking, provider-specific ingestion, generic schedulers or a new event bus merely for hypothetical integrations.

**D2 — Local capture is the next delivery.** Improve the current item-registration flow (primarily frontend) using existing APIs and domain constructs where they suffice. Favor minimal, reversible changes.

**D3 — Preserve a source-independent application boundary.** Frontends and future adapters are different sources of **commands/observations**, not different authorities over the data. They must use validated, authorized, Space-scoped domain operations. For the current increment this means **reuse the existing Flask resource endpoints**; extracting shared backend application services is only justified when another real entry point needs them, or existing logic needs consolidation. Do not add a speculative abstraction layer.

**D4 — Preserve existing invariants.** Resource mutations must enforce Space isolation, RBAC, transactional consistency, audit-event emission and append-only event history. Browser clients never provide trusted identity headers. External observations must not silently become confirmed purchases or physical placements.

**D5 — Preserve the existing Home Assistant integration.** It remains supported as an existing specialized import flow. This ADR **does not require removing it or refactoring it**. A future reconciliation of HA's import path with shared application services may be proposed separately, supported by tests.

**D6 — Document future capabilities without implementing them.** Maintain an explicitly noncommittal backlog, including discovery criteria and external dependencies. New architectural decisions are made when evidence supports a concrete use case.

## Consequences

### Benefits

- Delivers near-term user value without delaying on third-party availability or generic infrastructure.
- Reduces speculative architecture and migration risk.
- Leaves the existing event, auth and hierarchy contracts intact.
- Makes future integration work easier by explicitly identifying the boundary at which observations become authorized domain changes.

### Costs / known trade-offs

- Backend CRUD currently lives substantially in Flask routes rather than a shared service layer; the desired boundary is **an architectural direction**, not fully implemented.
- The existing HA importer is a point integration. Further adapters may reveal inconsistencies requiring refactoring.
- No generic import/reconciliation API is available in the near term; manual entry remains the supported path for most external data.

## Alternatives considered

| Alternative | Reason not selected now |
|---|---|
| Full Home Assistant-style plugin system first | High cost and speculative contracts before validation of the immediate user problem |
| Direct writes from each adapter into `items`/`containers` | Risks authorization bypass, inconsistent semantics, duplicate records, and missing audit events |
| Redesign the full resource domain now to model purchases and inventory lots | Mixes future Food/Economy needs with current Assets MVP without evidence |
| Avoid planning for integrations entirely | Encourages hidden coupling and throws away useful product hypotheses |

## Guardrails for implementation

1. Do not modify the `v0.1.0-rc.1` tag or rewrite its documented release evidence. The supplied ZIP is a snapshot without Git metadata; verify the tag in the real repository before branching.
2. Reuse `POST /api/spaces/{space_id}/containers/{container_id}/items` for simple capture; it already supplies default fields via the Pydantic item schema. Keep any API changes backward-compatible.
3. Preserve Space isolation and role checks (`space:write` for item creation); keep actor attribution and `ITEM_CREATED` emission within the same transaction.
4. Never send `Remote-User`, `Remote-Subject` or `X-PRP-Proxy-Secret` from the browser; these belong to the verified proxy boundary.
5. Preserve HA import protections, including preview behavior, outbound request validation and secret redaction.
6. For future imported data, specify provenance and deduplication before automatic write-back. Differentiate observation, purchase confirmation, delivery, inventory increment and inferred storage location.
7. Avoid introducing persistent provider-specific columns into core tables without a demonstrated need and migration plan.
8. Any migrations require Alembic, backward-compatible testing and an explicit data-safety plan. The immediate Quick Capture increment is expected to need **no migration**.

## Revisit this ADR when

- One concrete external integration has documented authorized access and repeatable sample data;
- a second real ingestion path needs to perform the same resource operations;
- product discovery validates acquisition-to-inventory workflows and highlights a shared domain contract;
- existing controllers demonstrably duplicate business invariants or impede auditing/testing; or
- background synchronization/reconciliation becomes a tested user need.

## Verification checklist for current increment

- Quick Capture works through the existing item-creation API and persists after reload.
- Existing create/update/move flows and search remain functional.
- Unauthorized and cross-Space requests remain denied.
- Exactly one item and the expected auditable event are created for each successful user action; failure does not produce a phantom UI success.
- Existing HA import and its security tests remain intact.
- No new provider connector, import framework, schema migration or speculative data field is required for the UI improvement.

## References in current codebase

- `app/api/items.py` — create/update operations and event emission
- `app/api/containers.py` — container creation and hierarchy rules
- `app/api/auth.py` — authorization and verified identity handling
- `app/services/event_service.py` — Space-scoped event emission and payload sanitization
- `app/api/integrations.py`, `app/services/ha_importer.py` — existing Home Assistant importer
- `frontend/src/components/AddItemModal.tsx` — current item-creation form
- `frontend/src/components/ContainerDetail.tsx` — current selected-container context
- `docs/RELEASE_BASELINE_v0.1.0-rc.1.md` — release baseline and constraints
