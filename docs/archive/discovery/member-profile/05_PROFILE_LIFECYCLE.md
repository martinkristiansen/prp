# 05 — Profile Lifecycle, Account Claiming & Delegation Operations

- **Document status:** Discovery Deliverable (Revised Conceptual Specification — **Not Implemented**)
- **Related:** [02_CONCEPTUAL_DOMAIN_MODEL.md](./02_CONCEPTUAL_DOMAIN_MODEL.md), [03_AUTHORIZATION_AND_DELEGATION.md](./03_AUTHORIZATION_AND_DELEGATION.md), [04_PRIVACY_AND_EVENT_BOUNDARIES.md](./04_PRIVACY_AND_EVENT_BOUNDARIES.md), [09_OPEN_DECISIONS_AND_RISKS.md](./09_OPEN_DECISIONS_AND_RISKS.md)

---

## 1. Lifecycle State Machines

### 1.1 `MemberProfile` Lifecycle

```mermaid
stateDiagram-v2
    [*] --> ACTIVE : create_profile (RESIDENT or GUEST)
    ACTIVE --> ARCHIVED : archive_profile (OWNER)
    ARCHIVED --> ACTIVE : restore_profile (OWNER)
    ACTIVE --> EXPIRED : guest_ttl_elapsed (GUEST only)
    EXPIRED --> ACTIVE : renew_guest_profile (OWNER, new expires_at)
    EXPIRED --> ARCHIVED : archive_profile (OWNER)
    ACTIVE --> ERASED : erase_profile (irreversible)
    ARCHIVED --> ERASED : erase_profile (irreversible)
    EXPIRED --> ERASED : erase_profile (irreversible)
    ERASED --> [*]
```

### 1.2 `SpaceMembership` Lifecycle

```mermaid
stateDiagram-v2
    [*] --> ACTIVE : grant_membership (OWNER / bootstrap)
    ACTIVE --> REVOKED : revoke_membership (OWNER / self-leave / account-delete)
    REVOKED --> ACTIVE : regrant_membership (OWNER, preserves stable actor_id)
```

> **Key Principle:** `SpaceMembership` rows are **never hard-deleted** while `events` or creator columns reference them; `REVOKED` immediately terminates access in `authorize_space_access` (`404 Space not found`), while `user_account_id` becomes `NULL` (`ON DELETE SET NULL`) if the underlying `UserAccount` is deleted.

---

## 2. Conceptual Operations Specification (All 9 Required Operations)

### Operation 1 — Create Passive Profile
- **Purpose:** Add a household member (e.g., child, partner without login) or temporary guest to a Space without creating a `UserAccount` or `SpaceMembership`.
- **Authorization:** `OWNER` (`space:admin`) for `RESIDENT`; `OWNER` or `MEMBER` (`space:write`) for temporary `GUEST` *(Open Decision `OD-01`)*.
- **Preconditions:** Valid `space_id`; non-empty trimmed `display_name` (1–100 chars); `profile_kind in ('RESIDENT', 'GUEST')`; if `GUEST`, `expires_at` MUST be in the future (or defaulted, e.g., +7 days).
- **State Changes:** Inserts `MemberProfile(space_id, membership_id=None, display_name, profile_kind, household_role, status='ACTIVE', expires_at)`.
- **Audit Event:** `MEMBER_PROFILE_CREATED` `{profile_id, profile_kind, has_membership: false, expires_at}` with `actor_id = caller.membership_id`.
- **Edge Cases:** Duplicate `display_name` in the same Space — warn or allow (do not use `display_name` as an identifier; UUID is always canonical).

### Operation 2 — Link Verified Account (Admin Link & Future Claim Flow)
- **Purpose:** Bind an existing passive `MemberProfile` (`membership_id IS NULL`) to a verified authenticated `SpaceMembership` in the **same Space** (e.g., when a child gets an Authentik login or a partner joins the app).
- **Authorization:** `OWNER` (`space:admin`) for direct admin-linking; OR authenticated user redeeming a single-use `OWNER`-issued claim token (`OD-03`).
- **Hard Security Preconditions:**
  1. Target `SpaceMembership` MUST have `status == 'ACTIVE'`, `space_id == profile.space_id`, and a verified `UserAccount` (`status == 'ACTIVE'`, `subject_id IS NOT NULL`).
  2. **NEVER match or auto-link by email or username** (`Remote-Email` / `UserAccount.email`).
  3. Target `MemberProfile` MUST have `status == 'ACTIVE'` and `membership_id IS NULL`.
  4. Target `SpaceMembership` MUST NOT already be linked to another `MemberProfile` (`uq_member_profiles_space_membership`) and MUST NOT have previously been linked to a **different** `MemberProfile` (prevents silent historical actor re-attribution — see `OD-18`).
- **State Changes:** Sets `profile.membership_id = membership.id`, `profile.updated_at = now()`.
- **Cross-Domain Effects:** Zero changes needed to `TaskInstance` or `RewardLedger` — all historical tasks and points earned while passive automatically belong to the newly linked user!
- **Audit Event:** `MEMBER_PROFILE_LINKED` `{profile_id, membership_id, link_method}` (no `email`, no `subject_id`).

### Operation 3 — Unlink Account
- **Purpose:** Detach a `MemberProfile` from its `SpaceMembership` so the profile continues as a passive participant (e.g., separating household participation from login access without losing chore/reward history).
- **Authorization:** `OWNER` (`space:admin`).
- **Preconditions:** `profile.space_id == space_id`, `profile.membership_id IS NOT NULL`.
- **State Changes:** Sets `profile.membership_id = None`, `profile.updated_at = now()`. Does **not** automatically revoke `SpaceMembership` (caller may invoke Revoke separately or as an atomic combined action).
- **Audit Event:** `MEMBER_PROFILE_UNLINKED` `{profile_id, previous_membership_id, reason_code: "ADMIN_UNLINK"}`.

### Operation 4 — Revoke Space Membership
- **Purpose:** Terminate a `UserAccount`'s access to a Space.
- **Authorization:** `OWNER` (`space:admin`), OR self-leave by any authenticated `MEMBER`/`VIEWER` (and `OWNER` only if another `ACTIVE` `OWNER` exists).
- **Critical Precondition (Last-OWNER Guard):** If target `membership.role.name == 'OWNER'`, verify `COUNT(ACTIVE OWNER memberships in space_id) > 1`. If `== 1`, **refuse with `409 Conflict`** (`"Cannot revoke the last active OWNER of a Space; transfer ownership first."`).
- **State Changes:**
  - Sets `membership.status = 'REVOKED'`, `membership.revoked_at = now()`.
  - Linked `MemberProfile` handling *(Open Decision `OD-04`, recommended default: auto-unlink `profile.membership_id = None` and keep profile `ARCHIVED` unless `OWNER` explicitly chooses `keep_passive`)*.
- **Immediate Effect:** Next request by that `UserAccount` to `space_id` fails `authorize_space_access` with `404 Space not found` (non-leaking).
- **Audit Event:** `SPACE_MEMBERSHIP_REVOKED` `{membership_id, previous_role_name, reason_code}` (+ `MEMBER_PROFILE_UNLINKED` if unlinked).

### Operation 5 — Archive Profile
- **Purpose:** Soft-retire a `MemberProfile` that is no longer active in daily household operations while preserving its readable `display_name` for Space history (e.g., older child moved out). Reversible via Restore.
- **Authorization:** `OWNER` (`space:admin`).
- **Preconditions:** `profile.status in ('ACTIVE', 'EXPIRED')`.
- **State Changes:** Sets `profile.status = 'ARCHIVED'`, `profile.archived_at = now()`.
- **Cross-Domain Effects (executed even if optional modules are disabled):**
  - Removed from active task assignee pickers and `ROUND_ROBIN` rotation.
  - `TaskDefinition.default_assignee_profile_id` referencing this profile is cleared (`NULL`), and `last_assigned_profile_id` cleared (`NULL`).
  - Existing pending `TaskInstance.assigned_profile_id` -> unassigned (`NULL`, returning to `BOUNTY_POOL` or awaiting reassignment); completed `TaskInstance` and `RewardLedger` rows remain intact.
- **Audit Event:** `MEMBER_PROFILE_ARCHIVED` `{profile_id, previous_status}`.

### Operation 6 — Expire Guest Profile (Revised `OD-21`)
- **Purpose:** Deactivate time-bound `GUEST` profiles once `expires_at <= now()`.
- **Recommended Initial Mechanism (`OD-21` — Lazy Validation-Time Expiration):**
  - Rather than requiring a background cron job that must emit synthetic system-actor events (`OD-15`), compute effective expiration at read & validation time: a `GUEST` profile with `expires_at <= now()` is treated as `EXPIRED` by all pickers, assignment validators, and (if linked to a guest membership) `authorize_space_access`!
  - Explicit `OWNER` archival or renewal (`new expires_at`) persists the state transition with `actor_id = OWNER's SpaceMembership.id`.
  - If background persistence of `EXPIRED` is ever added later, it depends on `OD-15` (truthful system-generated event attribution without synthetic human users).
- **Guest Access vs. Participation (`OD-21`):** Distinguish passive guest participation (no login, `membership_id IS NULL`) from temporary guest access (`VIEWER`/`MEMBER` membership with `expires_at` enforced in `authorize_space_access`).

### Operation 7 — Export Personal Data (Simple Product Export vs. Full DSAR)
- **Purpose:** Provide a structured, machine-readable JSON export of structured database records relating to an authenticated user (or a passive profile exported by a Space `OWNER`).
- **Scope Honesty:** Explicitly positioned as a **self-service product data export** covering structured DB tables — **NOT** a complete formal Data Subject Access Request (DSAR) workflow (which also encompasses server logs, 14-day backup retention windows, and manual review of free-text fields in shared household notes — see `OD-20`).
- **Authorization:**
  - **Account-scoped export:** Authenticated `UserAccount` exports their own data across all Spaces where they hold an `ACTIVE` `SpaceMembership`.
  - **Space-scoped profile export:** `OWNER` (`space:admin`) may export a passive profile's Space-local data.
- **Export Contents:**
  - `user_account`: `id`, `auth_provider`, `subject_id`, `email`, `status`, `created_at` (account-scoped only).
  - `memberships`: list of `{space_id, space_name, membership_id, role_name, status, created_at}`.
  - `profiles`: `{profile_id, space_id, display_name, profile_kind, household_role, status, expires_at, created_at}`.
  - `domain_records`: `TaskInstance` rows assigned to the profile, `RewardLedger` entries for the profile, `Event` rows where `actor_id == membership_id` (payload passed through `sanitize_payload`).
- **Privacy Guard:** Export MUST strictly exclude other Space members' PII (other profiles' display names/emails, other users' `subject_id`s) and all credentials/secrets.

### Operation 8 — Erase Personal Data (Profile Erasure — GDPR Art. 17)
- **Purpose:** Irreversibly scrub personal identifying data from a `MemberProfile` while preserving Space operational integrity and immutable append-only audit/reward ledgers.
- **Authorization:** `OWNER` (`space:admin`) for any profile in the Space, OR linked user erasing their own profile *(if permitted by policy — see `OD-05`)*.
- **Preconditions:** `profile.status != 'ERASED'`.
- **State Changes (Atomic Transaction):**
  1. Scrub PII: `profile.display_name = None`, `profile.household_role = None`, `profile.expires_at = None`, `profile.membership_id = None`, `profile.status = 'ERASED'`, `profile.erased_at = now()`.
  2. Clear mutable task pointers (even if `tasks` module is disabled): `TaskDefinition.default_assignee_profile_id = None`, `TaskDefinition.last_assigned_profile_id = None`, pending `TaskInstance.assigned_profile_id = None`.
  3. Preserve immutable history: completed `TaskInstance`, `RewardLedger`, and `Event` rows remain untouched; read-time resolvers display `"Former member"` / `"Tidligere medlem"`.
  4. *(Future hook)* If profile avatars are ever added, delete blobs via `StorageBackend.delete()`.
- **Audit Event:** `MEMBER_PROFILE_ERASED` `{profile_id, erasure_scope, cleared_fields}` (zero old PII).
- **Idempotency:** Repeating erase on an already-`ERASED` profile returns `200 OK` (no-op, no duplicate event).

### Operation 9 — Delete Account (`UserAccount` Erasure) & Account Suspension (`OD-05`, `OD-14`)
- **Account Suspension (`SUSPENDED`) vs. Deletion:** Instance admin may suspend a compromised `UserAccount` (`status = 'SUSPENDED'`) without mutating `SpaceMembership` or `MemberProfile`; reactivation (`SUSPENDED -> ACTIVE`) restores access cleanly (`OD-14`).
- **Account Deletion Purpose:** Permanently remove/scrub an instance-level `UserAccount` across the entire PRP instance, strictly distinguished from single-Space access revocation and Space-local profile erasure (`OD-05`).
- **Authorization:** The authenticated `UserAccount` itself (self-service) OR instance administrator CLI.
- **Critical Precondition (Sole-OWNER Refusal + Concurrency Lock `PPL-044`):** Lock affected `Space` rows (`with_for_update()` on PostgreSQL) and query all Spaces where `user_account_id` has an `ACTIVE` `OWNER` `SpaceMembership`. If for **any** Space they are the sole `ACTIVE` `OWNER`, **refuse with `409 Conflict`** listing the blocking Space IDs and instructing the user to transfer ownership (`transfer_space_ownership`) or close the Space first.
- **State Changes (Atomic Transaction):**
  1. Revoke all `SpaceMembership` rows belonging to `user_account_id` (`status = 'REVOKED'`, `revoked_at = now()`, `user_account_id = None` — satisfying `CHECK ((status != 'ACTIVE') OR (user_account_id IS NOT NULL))`!), emitting `SPACE_MEMBERSHIP_REVOKED` (`reason_code = 'ACCOUNT_DELETED'`) in each affected Space.
  2. Handle linked `MemberProfile`s across those Spaces via registered `ProfileLifecycleHook`s (`OD-16`) per Policy `OD-05`.
  3. Hard-delete `UserAccount` row (or scrub `subject_id = None`, `email = None`, `status = 'ERASED'`, `deleted_at = now()`).
- **Immediate Effect:** Next proxy request with that `(identity_provider, subject_id)` fails closed with `401 Unauthorized`.

---

## 3. Administering & Claiming Passive Profiles Safely

**[Proposal]** Typical household journey:
1. **Year 1:** `OWNER` creates passive `MemberProfile("Emma", profile_kind='RESIDENT', household_role='CHILD', membership_id=NULL)`. Parents assign chores to Emma and mark them completed (`actor_id = parent`, `beneficiary_profile_id = Emma`); Emma accumulates reward points.
2. **Year 3:** Emma gets her own Authentik login (`Remote-Subject = "auth-uid-emma"`).
3. **Claim / Link Flow (Two supported paths, zero silent email matching):**
   - **Path A — Admin-Initiated Link (People Foundations MVP):** `OWNER` adds Emma's verified `UserAccount` as a `MEMBER` (`SpaceMembership`), then invokes `POST /api/spaces/<id>/people/<profile_id>/link` with `membership_id`.
   - **Path B — One-Time Claim Token (Subsequent enhancement, `OD-03`):** `OWNER` generates a short-lived, single-use, hashed claim token bound to `(space_id, profile_id, intended_role_id)`. Emma authenticates via Authentik (verified `subject_id`), submits the claim token, and PRP atomically creates her `UserAccount` (if new) + `SpaceMembership` + links `MemberProfile.membership_id` — eliminating manual `subject_id` copy-pasting while remaining 100% resistant to email-spoofing takeover.
