# PRP Platform Integrity Release — Architectural & Product Decision Register (GATE A / GATE B)

**Epic:** `STAB-01`  
**Status:** Open for Product Owner Approval at GATE A  
**Policy:** No production code changes that alter accepted ADR semantics, identity models, guest access semantics, immutable ledger behavior, or rollback guarantees will begin until the relevant decision below is approved by the Product Owner.

---

## Decision Summary Table

| ID | Topic | Gate | Impacted Findings | Target WP | Recommendation |
|---|---|---|---|---|---|
| `DEC-001` | Authoritative location of guest access expiration | **GATE B** (`ADR-0004` D1/D2/OD-21) | `BUG-001`, `BUG-002`, `BUG-006` | `WP-01` | Additive `SpaceMembership.access_expires_at` + fail-closed `authorize_space_access()` |
| `DEC-002` | Platform Space creation (`POST /api/spaces`) eligibility | **GATE B** (Product semantics) | `BUG-002`, `DISC-003` | `WP-01` | Deny `GUEST`s (expired or unexpired); require `>= 1` active non-expired `RESIDENT` `OWNER`/`MEMBER` membership |
| `DEC-003` | `erase_member_profile` effect on linked `SpaceMembership` & idempotency | **GATE B** (`ADR-0004` OD-05) | `DISC-002`, `BUG-001` | `WP-02` | Unlink `membership_id`, clear `expires_at`, revoke linked `GUEST` (and self-erased) membership, allow `VIEWER` self-erase, return idempotent `200 OK` |
| `DEC-004` | Bidirectional `OD-18` provenance & reactivation after profile erasure | **GATE B** (`ADR-0004` OD-18) | `BUG-004`, `BUG-011`, `BUG-015` | `WP-02` | Unique `(space_id, original_profile_id)` + reverse provenance check; disallow reactivating a membership whose `original_profile_id` is `ERASED` |
| `DEC-005` | Immutable ledger privacy for new `Event` & `RewardLedger` writes | **GATE B** (`ADR-0004` OD-06/OD-17/OD-20) | `BUG-009` | `WP-03` | Strip user free-text/PII from new writes; use structured `reason_code` & UUIDs; preserve existing append-only rows unchanged |
| `DEC-006` | Removal of production `_resolve_by_uuid()` & legacy email auth fallback | **GATE B** (Auth compatibility) | `BUG-005` | `WP-01` | Remove `_resolve_by_uuid()` in prod proxy mode; scope email fallback to `identity_provider` and default disabled (`0`) |
| `DEC-007` | Removal of global `HA_URL`/`HA_TOKEN` env-var fallback | **GATE B** (`ADR-0001` / Integration ops) | `RISK-002` | `WP-05` | Require explicit per-request `ha_url` + `ha_token`; remove `PRP_ALLOW_PRIVATE_HA=1` from `.env.production.example` |
| `DEC-008` | Migration `011`–`015` upgrade guardrails & rollback policy | **GATE B** (`ADR-0004` D6/OD-13) | `RISK-003` | `WP-07` | Formalize **backup-and-restore** as sole rollback past `013`/`015`; make unsafe downgrades fail closed; restore pre-`011` pre-flight audit |
| `DEC-009` | Dependency locking & Vitest addition for frontend regression tests | **GATE A** (Tooling/Build) | `TECH-002`, `TECH-003` | `WP-06`, `WP-07` | Add pinned `requirements.lock` + `requirements-dev.txt`, pin Docker tags, add Vitest + RTL `devDependencies` |

---

## Detailed Decision Records

### DEC-001 — Authoritative Location of Guest Access Expiration
- **Context:** Currently `expires_at` lives solely on `MemberProfile` (`app/models/identity.py:230`). Archiving, erasing, or unlinking a `GUEST` profile causes `authorize_space_access()` (`app/core/authorization.py:88-92`) to skip expiration, creating a P0 permanent access bypass (`BUG-001`).
- **Options:**
  - *Option A (Recommended):* Add nullable `SpaceMembership.access_expires_at` (`DateTime(timezone=True)`) via non-destructive additive migration `016`, backfill from linked `GUEST` `MemberProfile.expires_at`, keep in sync when `OWNER` creates/extends a guest, and enforce `membership.access_expires_at <= now` directly in `authorize_space_access()`, `GET/POST /api/spaces`, and `count_effective_active_owners()`. Also keep fail-closed check if linked `GUEST` profile is expired.
  - *Option B:* Keep `expires_at` only on `MemberProfile` and block access whenever `profile is None` or `profile.status in ("ARCHIVED", "ERASED")`.
- **Trade-offs:** Option A cleanly separates **authorization** (`SpaceMembership`) from **participation** (`MemberProfile`), matching `ADR-0004` D1, and prevents any profile lifecycle change from ever extending Space access. Option B conflates participation state with authorization and breaks legitimate unlinked/archived administrative semantics.
- **Migration Implication:** Additive nullable column + backfill in migration `016` (safe, zero downtime risk).

### DEC-002 — Platform Space Creation (`POST /api/spaces`) Eligibility
- **Context:** `POST /api/spaces` (`app/api/spaces.py:122-160`) currently permits both **expired** (`BUG-002`) and **unexpired** (`DISC-003`) `GUEST`s with `MEMBER` role to create unlimited new Spaces and become permanent `OWNER` + `RESIDENT`, and picks an arbitrary membership without `ORDER BY` when `?space_id` is omitted.
- **Options:**
  - *Option A (Recommended):* Deny `POST /api/spaces` for `GUEST` memberships (both expired and unexpired). Determine eligibility deterministically across all active memberships of the `UserAccount`: allow if the account holds at least one `ACTIVE`, unexpired `RESIDENT` membership with `space:write` (`OWNER` or `MEMBER`).
  - *Option B:* Allow unexpired `GUEST`s with `MEMBER` role to create new Spaces, blocking only expired guests.
- **Trade-offs:** Option A prevents temporary household guests (e.g., a babysitter or visitor) from provisioning permanent Spaces on a private family server.

### DEC-003 — `erase_member_profile` Effect on Linked `SpaceMembership` & Idempotency
- **Context:** `erase_member_profile()` (`app/services/privacy_service.py:23-72`) currently leaves `SpaceMembership` `ACTIVE` and `profile.membership_id` linked (diverging from `05_PROFILE_LIFECYCLE.md:115`), raises `ValueError` on repeat call (diverging from `:120`), and requires `space:write` (blocking `VIEWER` self-erasure).
- **Options:**
  - *Option A (Recommended):* Clear `profile.expires_at = None`, unlink `profile.membership_id = None`, allow `VIEWER` self-erasure (`space:read` + `OWNER or is_self`), make repeat erasure idempotent (`200 OK`), and **revoke the linked `SpaceMembership`** when the erased profile is a `GUEST` or when self-erasing (guarded by last-OWNER `409`).
  - *Option B:* Unlink `membership_id = None` without revoking `SpaceMembership` (relying on `DEC-001` `access_expires_at` for guests).
- **Trade-offs:** Option A aligns code with `05_PROFILE_LIFECYCLE.md` and prevents an erased self-requesting user or erased guest from continuing to access the Space.

### DEC-004 — Bidirectional `OD-18` Provenance & Reactivation After Profile Erasure
- **Context:** `SpaceMembership.original_profile_id` prevents Membership A from linking to Profile B, but nothing prevents Profile A (once unlinked) from linking to Account B (`BUG-004`), transferring Human A's tasks, rewards, and PII export to Account B. Additionally, reactivating Membership A after Profile A is `ERASED` mints a second Profile Q (`original_profile_id != Q.id`, `BUG-011`/`BUG-015`).
- **Options:**
  - *Option A (Recommended):* Add partial unique index `uq_space_memberships_space_original_profile (space_id, original_profile_id) WHERE original_profile_id IS NOT NULL` + FK `(space_id, original_profile_id) -> member_profiles(space_id, id)` (additive migration `016`), verify target `MemberProfile` is not claimed by any other membership's `original_profile_id` before linking, and **forbid reactivating** a revoked membership whose `original_profile_id` is `ERASED` (require explicit new invitation/membership or future identity-recovery workflow).
  - *Option B:* Application-only check without DB unique constraint.
- **Trade-offs:** Option A enforces `OD-18` at both application and PostgreSQL constraint layers, closing race conditions permanently.

### DEC-005 — Immutable Ledger Privacy for New `Event` & `RewardLedger` Writes
- **Context:** `RewardLedger.reason` embeds `task_def.title` and arbitrary user `reason` text; `Event.payload` embeds `notes`, `reason`, `title`, `description`, `original_filename`, `kcs_applied`, `item_metadata`, and raw `updates` (`BUG-009`). Both tables are append-only (`OD-06`, `OD-17`, `OD-20`).
- **Options:**
  - *Option A (Recommended):* Stop writing user free text (`reason`, `notes`, `description`, `original_filename`, `kcs_applied` text, arbitrary `item_metadata`, raw `updates` values) into new `Event.payload` rows (emit entity UUIDs + structured codes/field-name lists only), and populate `RewardLedger.reason` with non-PII structured labels matching `reason_code` (or keep `reason_code` authoritative and stop storing arbitrary user strings in `RewardLedger.reason`). Existing historical rows remain untouched (`OD-20`).
  - *Option B:* Keep user-authored `title`/`reason` in `Event.payload`/`RewardLedger.reason` with UI warnings only.
- **Trade-offs:** Option A fulfills `ADR-0003` D4, `OD-06`, and `OD-17` cleanly without weakening append-only triggers. (Note: `ActivityFeed` UI will resolve entity names dynamically or show structured event labels where needed.)

### DEC-006 — Removal of Production `_resolve_by_uuid()` & Legacy Email Fallback
- **Context:** `app/core/auth.py:313-318, 336-341` falls back to `_resolve_by_uuid()` (matching `SpaceMembership.id`, which is exposed to all Space members in `/people` and `/events`) in **production proxy mode** (`BUG-005`). Legacy email lookup also lacks an `identity_provider` filter.
- **Options:**
  - *Option A (Recommended):* Remove `_resolve_by_uuid()` from production proxy mode completely (retain only in `development` mode if needed for local dev header `X-Dev-User-Id`); scope legacy email auth strictly to `UserAccount.identity_provider == provider` and default `PRP_ALLOW_LEGACY_EMAIL_AUTH=0` in all environments unless explicitly opted in.
- **Trade-offs:** Eliminates a P0 cross-provider account takeover vector. Confirm no production reverse proxy sends raw `SpaceMembership.id` UUIDs as `Remote-Subject`.

### DEC-007 — Removal of Global `HA_URL`/`HA_TOKEN` Env-Var Fallback
- **Context:** `app/api/integrations.py:41-42` falls back to server env vars `HA_URL`/`HA_TOKEN`, enabling any Space `OWNER` to supply an attacker `ha_url` without `ha_token` and exfiltrate the server's HA Bearer token (`RISK-002`).
- **Options:**
  - *Option A (Recommended):* Remove all global env-var fallbacks (`HA_URL`, `HOMEASSISTANT_URL`, `HA_TOKEN`, `HOMEASSISTANT_TOKEN`) from `app/api/integrations.py`; require explicit per-request `ha_url` + `ha_token` pair (consistent with `ADR-0001` deferring an integration credential framework); remove `PRP_ALLOW_PRIVATE_HA=1` from `.env.production.example` in favor of explicit `PRP_HA_TRUSTED_ENDPOINTS`.
  - *Option B:* Allow env-var fallback only when BOTH `ha_url` and `ha_token` are omitted AND restricted to a single configured Space ID.
- **Trade-offs:** Option A is simplest, completely eliminates cross-Space secret leakage, and avoids Space-ID hardcoding.

### DEC-008 — Migration `011`–`015` Guardrails & Formal Rollback Policy
- **Context:** `015_drop_legacy_users.py` is already `head` on `main` (`f9860ef`), while `entrypoint.prod.sh:48` runs `alembic upgrade head` automatically, `PPL-010` pre-flight audit is broken for pre-`011` DBs, `013` downgrade fails once passive rewards exist, and `015.downgrade()` silently wipes task assignments and re-grants access to `REVOKED`/`SUSPENDED` accounts (`RISK-003`).
- **Options:**
  - *Option A (Recommended):* Formally adopt **verified backup-and-restore** as the sole supported rollback strategy past `013_passive_rewards` / `015_drop_legacy_users`; convert unsafe `013`/`015` downgrades to explicit fail-closed `RuntimeError` refusals; restore pre-`011` raw-SQL audit mode in `scripts/migrate_user_identities.py`; update `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md` with the `OD-13` maintenance-window procedure.
- **Product Owner Confirmation Needed:** Does any live pre-`011` production database currently exist that will upgrade directly to this release?

### DEC-009 — Build Reproducibility & Frontend Test Tooling
- **Context:** `requirements.txt` uses unpinned `>=` floors and ships `pytest` in production; Docker base images are unpinned; frontend has zero unit tests (`TECH-002`, `TECH-003`).
- **Options:**
  - *Option A (Recommended):* Pin production Python dependencies (`requirements.lock` / pinned `requirements.txt`), split `requirements-dev.txt` (`pytest`, `playwright`), pin Docker base image tags (`node:20.x-alpine`, `python:3.12.x-slim`, `postgres:16.x-alpine`), and add lightweight `vitest` + `@testing-library/react` + `jsdom` as `devDependencies` in `frontend/package.json` (zero production bundle impact).
- **Trade-offs:** Minimal dev-only dependency addition enables deterministic automated regression testing of Space switching, RBAC UI, and passive profile selectors.
