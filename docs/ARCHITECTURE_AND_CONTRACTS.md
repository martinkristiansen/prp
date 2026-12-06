# PRP — Architecture & Platform Contracts

**Purpose:** The concise, authoritative technical reference for PRP's core contracts as implemented after `ADR-0003`, `ADR-0004`, `EPIC STAB-01`, and `PRP-CAP-040` (Alembic revision `017_media_image_picker`).

> For deeper historical rationale, see [ADRs](adr/) and `archive/stabilization/`. For coding & UX invariants, see [`.antigravity/rules.md`](../.antigravity/rules.md).

---

## 1. Identity & Participation Contract (`ADR-0004` + `STAB-01`)

PRP strictly separates three concerns:

| Entity | Scope | Purpose | Key Invariants |
| --- | --- | --- | --- |
| **`UserAccount`** (`user_accounts`) | Instance-wide *(explicit exception to `SpaceScopedMixin`)* | Authentication identity from a trusted IdP | Unique on `(identity_provider, subject_id) WHERE subject_id IS NOT NULL`. Status: `ACTIVE \| SUSPENDED \| ERASED`. Erased accounts clear `subject_id = NULL`, `email = NULL`. |
| **`SpaceMembership`** (`space_memberships`) | Space-scoped | Authorization, RBAC role (`OWNER`, `MEMBER`, `VIEWER`), and `Event.actor_id` | Status: `ACTIVE \| REVOKED`. Carries authoritative `access_expires_at` (`DEC-001`) and `original_profile_id` (`OD-18`). Unique partial index on `(space_id, original_profile_id) WHERE original_profile_id IS NOT NULL`. Never hard-deleted. |
| **`MemberProfile`** (`member_profiles`) | Space-scoped | Household participant (linked user, passive resident, or temporary guest) | `profile_kind IN ('RESIDENT', 'GUEST')`, `status IN ('ACTIVE', 'ARCHIVED', 'EXPIRED', 'ERASED')`. Optional `0..1` composite FK `(space_id, membership_id)` to `space_memberships`. Authoritative owner of `RewardLedger` balance and task assignments. |

### Bidirectional `OD-18` Provenance (`DEC-004`)
- A `SpaceMembership` may only ever be re-linked to its `original_profile_id`.
- A `MemberProfile` previously bound as another membership's `original_profile_id` cannot be linked to a different `SpaceMembership` (prevents silent transfer of historical tasks, rewards, and exports between humans).
- A revoked `SpaceMembership` whose `original_profile_id` is `ERASED` cannot be reactivated.
- Unlinking a profile does not trigger automatic recreation of a replacement profile on subsequent logins (`BUG-011`).

---

## 2. Authentication & Authorization Matrix

### Authentication Resolution (`app/core/auth.py`)
- **Production / Staging (`APP_ENV` in `production`, `staging`, `prod`):**
  - Requires `PRP_AUTH_MODE=proxy` and valid `X-PRP-Proxy-Secret`.
  - Resolves strictly on `(PRP_IDENTITY_PROVIDER, subject_id)` from `Remote-Subject` / `X-Authentik-Uid` / `Remote-User`.
  - `_resolve_by_uuid()` and silent email fallback are **strictly forbidden** (`PRP_ALLOW_LEGACY_UUID_AUTH=1` and `PRP_ALLOW_LEGACY_EMAIL_AUTH=1` fail fast at startup).
- **Development (`PRP_AUTH_MODE=dev`):**
  - Binds to the local dev owner (or explicit dev override) while still enforcing `UserAccount.status` (`SUSPENDED`/`ERASED` rejected).

### Space Authorization Ordering (`app/core/authorization.py`)
Every Space-scoped endpoint evaluates in strict order to prevent Space UUID enumeration and capability leaks:
1. **`401 Unauthorized`** — Missing/invalid proxy secret, unknown subject, or erased account.
2. **`404 Not Found`** — Space does not exist, or actor has no `ACTIVE` `SpaceMembership` in that Space.
3. **`403 Forbidden`** — Account is `SUSPENDED`, membership is an expired `GUEST` (`SpaceMembership.access_expires_at <= now` or linked `GUEST` profile expired), or role lacks the required capability (`space:read`, `space:write`, `space:import`, `space:admin`).
4. **`403 MODULE_DISABLED`** — Required optional module (`inventory`, `tasks`, `procurement`, `food`, `integrations`) is disabled for the Space. Core modules (`auth`, `spaces`, `people`, `events`, `media`, `search`) remain always active.

### Key Authorization Boundaries
- **Platform Space Creation (`POST /api/spaces`, `DEC-002`):** Denied to all `GUEST`s (active or expired). Requires at least one `ACTIVE`, unexpired `RESIDENT` membership with `space:write` (`OWNER` or `MEMBER`).
- **Field-Level Profile Editing (`PATCH /api/spaces/<id>/people/<pid>`, `BUG-003`):** Non-`OWNER` self-edit is strictly limited to `display_name`. Only `OWNER` may edit `expires_at` (which atomically syncs `SpaceMembership.access_expires_at`), `household_role`, or `eligible_for_rotation`.
- **Effective Last-OWNER Protection (`BUG-006`):** `count_effective_active_owners()` counts only `ACTIVE` `OWNER` memberships backed by an `ACTIVE` `UserAccount` with non-empty `subject_id`, non-guest/unexpired access, and non-archived/non-erased profile. Demotion, revocation, self-erasure, and account deletion all block (`409 Conflict`) if they would leave `0` effective owners.
- **Global Account Deletion (`DELETE /api/auth/account`, `BUG-012`/`BUG-013`):** Uses `require_current_account()` (does not require an active Space membership) and strict `StrictBool` JSON object validation (`extra="forbid"`).
- **Reward Redemption (`OD-02`):** `OWNER` may redeem for self or passive (`membership_id IS NULL`) profiles; `MEMBER` may redeem for self only; neither may redeem for another linked member (`403`).

---

## 3. Immutable Ledger & Privacy Contract (`DEC-005`)

- Both `events` and `reward_ledger` are **append-only** and guarded by PostgreSQL `BEFORE UPDATE OR DELETE` and `BEFORE TRUNCATE` triggers (and SQLite `UPDATE`/`DELETE` triggers).
- New writes to `events.payload` and `reward_ledger.reason` must **never** persist user free text (`notes`, `reason`, `description`, `original_filename`, `kcs_applied` prose) or person-PII (`display_name`, `email`, `subject_id`). Use pseudonymous UUIDs and structured `reason_code`s.
- Existing historical rows are never mutated; read-time sanitization in `event_service.py` protects legacy payloads.
- Profile erasure (`POST /people/<id>/erase`, `DEC-003`) is idempotent (`200 OK`), permits `VIEWER` self-erasure, clears `display_name`/`household_role`/`expires_at`/`membership_id`, revokes linked `GUEST` or self-erased memberships (subject to last-OWNER `409`), and triggers synchronous `ProfileLifecycleHook` cleanup across modules.

---

## 4. Concurrency, Lock Ordering & Transaction Integrity

- **Global Lock Order (`RISK-001`):** Always lock `UserAccount` **before** `Space` (ordered by `space_id ASC` when spanning multiple Spaces), then child rows (`MemberProfile`, `SpaceMembership`, `Item`, `ProcurementItem`) ordered by `id ASC`.
- **PostgreSQL `SpaceMembership` Locking Rule:** Because `SpaceMembership.user_account` uses `lazy="joined"` on nullable `user_account_id`, always use `.with_for_update(of=SpaceMembership)` on PostgreSQL (bare `.with_for_update()` fails on nullable outer joins).
- **Atomic Conditional State Transitions:**
  - Task `complete`, `snooze`, `claim`, `promote`, meal-plan `cook`, and procurement `receive` use atomic conditional `UPDATE ... WHERE status ...` (`rowcount == 1`) to prevent double-completion, task resurrection, and duplicate stock lots.
- **Post-Commit Storage Cleanup:** Media and recipe image deletions remove DB rows inside the transaction and delete files from `StorageBackend` via a post-commit hook (`schedule_post_commit_storage_delete`) so rolled-back transactions never lose files.
- **Service-Layer Context Independence:** Domain services (e.g., `receive_procurement_item`) use pure `is_module_enabled()` + `ModuleDisabledError` rather than `flask.g` so background threads and CLI scripts work cleanly outside a Flask request context.

---

## 5. Integration Security & Migration Boundaries

- **Home Assistant Importer (`RISK-002` / `DEC-007`):** Isolated behind the `integrations` module. Requires explicit per-request `ha_url` + `ha_token` (zero global env-var fallback). Enforces DNS-rebinding-safe `SafeHTTP(S)ConnectionPool`, blocks loopback/link-local/CGNAT/non-global IPs unless explicitly allowlisted via `PRP_HA_TRUSTED_ENDPOINTS`, sets `trust_env = False`, and caps responses at `10 MiB`.
- **Optional Representative Image Search (`PRP-CAP-040`):** Disabled by default unless `PRP_IMAGE_SEARCH_PROVIDER` (`wikimedia` or `brave`) is explicitly configured server-side; API credentials (`PRP_BRAVE_SEARCH_API_KEY`) never leave the backend. Uses a narrow `ImageSearchProvider` protocol (`app/services/image_search_service.py`, respecting `ADR-0001`) and an independent strict public-egress HTTPS client (`app/core/outbound_http.py`: HTTPS-only, unconditional public-IP DNS-rebinding protection, `trust_env = False`, validated redirect hops, SVG/non-raster blocking, and byte caps). Search candidates carry short-lived HMAC-signed `selection_token`s bound to `space_id`; preview thumbnails are server-proxied (`nosniff`, `CSP: default-src 'none'`), and confirmed imports run through `media_service` (Pillow validation, EXIF/GPS stripping, WebP via `StorageBackend`) with `image_origin='REPRESENTATIVE'`, preserved provenance/licensing metadata, and PII-free `MEDIA_UPLOADED` / `MEDIA_ADDED` (`+3` own photo / `+1` representative) records.
- **Migration & Rollback Policy (`DEC-008`):**
  - Pre-`011` databases can run `scripts/migrate_user_identities.py --audit-preflight --strict` (auto-detects legacy `users` schema via raw SQL).
  - Migrations `013_passive_rewards` and `015_drop_legacy_users` fail closed on `downgrade()` if passive rewards or lifecycle states would be lost (overrideable only via `PRP_ALLOW_UNSAFE_DOWNGRADE=1`).
  - **Verified `.dump` backup-and-restore is the sole supported production rollback past `013`/`015`.**
