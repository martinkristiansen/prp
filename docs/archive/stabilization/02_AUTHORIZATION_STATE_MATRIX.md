# PRP Platform Integrity Release — Authorization State Matrix

**Epic:** `STAB-01`  
**Status:** WP-00 Verified (Current vs. Target)  
**Related Findings:** `BUG-001`, `BUG-002`, `BUG-003`, `BUG-005`, `BUG-006`, `BUG-012`, `BUG-016`, `DISC-001`, `DISC-002`, `DISC-003`, `DISC-010`, `DISC-011`  
**Related Decisions:** `DEC-001`, `DEC-002`, `DEC-003`, `DEC-006`

---

## 1. Effective Authorization Layers

Authorization in PRP is governed by four independent layers (`ADR-0004` D4):

1. **Authentication (`UserAccount`)**: Valid proxy secret + server-configured `(identity_provider, subject_id)`. Must NOT fall back to raw `SpaceMembership.id` UUID in production (`BUG-005`, `DEC-006`).
2. **Account Lifecycle (`UserAccount.status`)**: `ACTIVE` | `SUSPENDED` | `ERASED`.
3. **Space Authorization (`SpaceMembership`)**: `status` (`ACTIVE` | `REVOKED`), `role` (`OWNER` | `MEMBER` | `VIEWER`), and **access expiration** (`access_expires_at` proposed in `DEC-001`, currently stored only on `MemberProfile.expires_at`).
4. **Domain Participation (`MemberProfile`)**: `profile_kind` (`RESIDENT` | `GUEST`), `status` (`ACTIVE` | `ARCHIVED` | `ERASED` + lazy `EXPIRED`), linking state (`LINKED` | `UNLINKED` | `PASSIVE`).

---

## 2. Space-Scoped & Platform Operations Matrix (Current vs. Target)

| Account Status | Membership Status | Role | Profile Kind / Expiry | Profile Status / Link | Space Read (`GET /spaces/<id>/*`) | Space Write (`POST/PATCH`) | `GET /api/spaces` | `POST /api/spaces` | `DELETE /api/auth/account` |
|---|---|---|---|---|---|---|---|---|---|
| `ACTIVE` | `ACTIVE` | `OWNER` | `RESIDENT` | `ACTIVE` (Linked) | **Now:** 200 / **Target:** 200 | **Now:** 200 / **Target:** 200 | **Now:** Lists / **Target:** Lists | **Now:** 201 / **Target:** 201 | **Now:** 409 if sole OWNER else 200 / **Target:** Same (no `space_id` req) |
| `ACTIVE` | `ACTIVE` | `MEMBER` | `RESIDENT` | `ACTIVE` (Linked) | **Now:** 200 / **Target:** 200 | **Now:** 200 / **Target:** 200 | **Now:** Lists / **Target:** Lists | **Now:** 201 / **Target:** 201 | **Now:** 404 if not in default Space / **Target:** 200 (`BUG-012`) |
| `ACTIVE` | `ACTIVE` | `VIEWER` | `RESIDENT` | `ACTIVE` (Linked) | **Now:** 200 / **Target:** 200 | **Now:** 403 / **Target:** 403 | **Now:** Lists / **Target:** Lists | **Now:** 403 / **Target:** 403 | **Now:** 404 if not in default Space / **Target:** 200 (`BUG-012`) |
| `ACTIVE` | `ACTIVE` | `MEMBER` | `GUEST` (Unexpired) | `ACTIVE` (Linked) | **Now:** 200 / **Target:** 200 | **Now:** 200 / **Target:** 200 | **Now:** Lists / **Target:** Lists | **Now:** 201 (`DISC-003`) / **Target:** 403 (`DEC-002`) | **Now:** 200 / **Target:** 200 |
| `ACTIVE` | `ACTIVE` | `MEMBER` | `GUEST` (**Expired**) | `ACTIVE` (Linked) | **Now:** 403 / **Target:** 403 | **Now:** 403 / **Target:** 403 | **Now:** **Lists (`BUG-002`)** / **Target:** Excluded | **Now:** **201 OWNER (`BUG-002`)** / **Target:** 403 | **Now:** **403 (`BUG-012`)** / **Target:** 200 |
| `ACTIVE` | `ACTIVE` | `MEMBER` | `GUEST` (Expired or Unexpired) | **`ERASED` (Linked)** | **Now:** **200 BYPASS (`BUG-001`)** / **Target:** 403 | **Now:** **200 BYPASS (`BUG-001`)** / **Target:** 403 | **Now:** **Lists** / **Target:** Excluded | **Now:** **201 OWNER** / **Target:** 403 | **Now:** 200 / **Target:** 200 |
| `ACTIVE` | `ACTIVE` | `MEMBER` | `GUEST` (Expired) | **`ARCHIVED` (Linked)** | **Now:** **200 BYPASS (`BUG-001`)** / **Target:** 403 | **Now:** **200 BYPASS (`BUG-001`)** / **Target:** 403 | **Now:** **Lists** / **Target:** Excluded | **Now:** **201 OWNER** / **Target:** 403 | **Now:** 200 / **Target:** 200 |
| `ACTIVE` | `ACTIVE` | `MEMBER` | `GUEST` (Expired) | **Unlinked (`profile=None`)** | **Now:** **200 BYPASS (`BUG-001`)** / **Target:** 403 | **Now:** **200 BYPASS (`BUG-001`)** / **Target:** 403 | **Now:** **Lists** / **Target:** Excluded | **Now:** **201 OWNER** / **Target:** 403 | **Now:** 200 / **Target:** 200 |
| `ACTIVE` | `REVOKED` (or 0 memberships) | Any | Any | Any | **Now:** 404 / **Target:** 404 | **Now:** 404 / **Target:** 404 | **Now:** `{"spaces": []}` / **Target:** Same | **Now:** 404/401 / **Target:** 403 | **Now:** **404/401 (`BUG-012`)** / **Target:** 200 |
| `SUSPENDED` | `ACTIVE` | Any | Any | Any | **Now:** 403 (dev fallback leaks `DISC-011`) / **Target:** 403 always | **Now:** 403 / **Target:** 403 | **Now:** 403 / **Target:** 403 | **Now:** 403 (dev leaks) / **Target:** 403 | **Now:** 403 / **Target:** 403 (admin-controlled) |
| `ERASED` | `REVOKED` | Any | Any | `ERASED` | **Now:** 401 / **Target:** 401 | **Now:** 401 / **Target:** 401 | **Now:** 401 / **Target:** 401 | **Now:** 401 / **Target:** 401 | **Now:** 401 / **Target:** 401 |

---

## 3. Field-Level Authorization Matrix — `PATCH /api/spaces/<space_id>/people/<profile_id>` (`BUG-003`)

| Field | `OWNER` editing any `ACTIVE` profile | `MEMBER` editing **self** (`RESIDENT`) | `MEMBER` editing **self** (`GUEST`) | `MEMBER` editing **other** | `VIEWER` editing self/other | Any actor editing `ARCHIVED`/`ERASED` |
|---|---|---|---|---|---|---|
| `display_name` | Allow | Allow | Allow | Deny (403) | Deny (403) | Deny (400/409) *(Now: `ARCHIVED` allowed — `DISC-010`)* |
| `household_role` | Allow | **Now:** Allow / **Target:** Deny (403) or OWNER-only | **Now:** Allow / **Target:** Deny (403) | Deny (403) | Deny (403) | Deny |
| `eligible_for_rotation` | Allow | **Now:** Allow / **Target:** OWNER-only (403) | **Now:** Allow (`BUG-003`) / **Target:** Deny (403) | Deny (403) | Deny (403) | Deny |
| `expires_at` | Allow (`GUEST` only; reject for `RESIDENT` per `DISC-010`) | **Now:** Allow (`DISC-010`) / **Target:** Deny (403/400) | **Now:** **ALLOW SELF-RENEWAL (`BUG-003` P0)** / **Target:** **Deny (403)** | Deny (403) | Deny (403) | Deny |
| `membership_id` / `profile_kind` / `status` | Deny (`extra="forbid"` -> 400) | Deny (400) | Deny (400) | Deny (400) | Deny (400) | Deny (400) |

---

## 4. Profile Self-Erasure & Reward Redemption Matrix

### 4.1 `POST /api/spaces/<space_id>/people/<profile_id>/erase` (`DISC-002`, `DEC-003`)
- **Current:** Requires `space:write` (`app/api/people.py:159`), blocking `VIEWER` self-erasure; leaves `SpaceMembership` `ACTIVE` and `profile.membership_id` linked; returns 400 on repeat call.
- **Target:** Require `space:read` at route level, enforce `OWNER or is_self` in service (allowing `VIEWER` self-erasure); unlink `membership_id = None`, clear `expires_at = None`, handle linked `SpaceMembership` per `DEC-003`, and return idempotent `200 OK` on repeat call (`05_PROFILE_LIFECYCLE.md:115, 120`).

### 4.2 `POST /api/spaces/<space_id>/rewards/redeem` (`OD-02`, `BUG-010`, `BUG-015`)
- **OWNER:** May redeem for self (`ACTIVE`) or any `ACTIVE` passive profile (`membership_id IS NULL`). **Denied (403)** for another linked member's profile.
- **MEMBER:** May redeem for self (`ACTIVE`) only. **Denied (403)** for passive profiles and other members.
- **VIEWER:** Denied (`403`, lacks `space:write`).
- **Service Guard (`BUG-015`):** `actor_role_name` MUST be required and fail-closed (`if not role_upper or role_upper != "OWNER"`), never fail-open when omitted.

---

## 5. Effective `OWNER` Definition (Last-OWNER Invariant & Administrative CLI)

Applies uniformly to:
- `change_membership_role` (`app/services/membership_service.py`)
- `revoke_space_membership` (`app/services/membership_service.py`)
- `delete_user_account` (`app/services/privacy_service.py`)
- `set_user_account_status` (`app/services/identity_service.py`)
- `transfer_space_ownership` (`app/database.py` & `scripts/transfer_ownership.py`)
- `bootstrap_production_database` (`app/database.py`)

A `SpaceMembership` counts as an **Effective Authorized OWNER** if and only if ALL of the following hold:
1. `SpaceMembership.space_id == target_space_id`
2. `SpaceMembership.status == "ACTIVE"`
3. `Role.name == "OWNER"` (with `Role.space_id == target_space_id`)
4. `UserAccount.status == "ACTIVE"` and `UserAccount.identity_provider == configured_provider` and `(UserAccount.subject_id or "").strip() != ""`
5. Access is **not expired** (`SpaceMembership.access_expires_at is None or access_expires_at > now` per `DEC-001`) and linked `MemberProfile` (if any) is NOT `GUEST`, NOT `EXPIRED`, NOT `ERASED`, and NOT `ARCHIVED`.

Any operation that would reduce the count of **Effective Authorized OWNERs** in a Space below `1`, or grant/promote/transfer `OWNER` to an identity that fails criteria (4)–(5), MUST be rejected with `409 Conflict` / `400 Bad Request` (`BUG-006`, `BUG-016`, `DISC-001`).
