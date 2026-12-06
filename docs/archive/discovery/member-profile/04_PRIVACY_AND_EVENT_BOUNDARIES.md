# 04 — Privacy & Event Architecture Boundaries (Revised)

- **Document status:** Discovery Deliverable (Revised Privacy Audit & Proposal — **Not Implemented for People Foundations**)
- **Baseline:** Post-Track A Platform Hardening (`app/services/event_service.py`, `app/schemas/events.py`, `tests/test_phase3_infra_and_pii.py`, `ADR-0003` D4)
- **Related:** [01_EXISTING_IDENTITY_DEPENDENCIES.md](./01_EXISTING_IDENTITY_DEPENDENCIES.md), [05_PROFILE_LIFECYCLE.md](./05_PROFILE_LIFECYCLE.md), [06_MIGRATION_STRATEGY.md](./06_MIGRATION_STRATEGY.md), [10_PLATFORM_HARDENING_REPORT.md](./10_PLATFORM_HARDENING_REPORT.md)

> **Non-Negotiable Constraint:** Existing `events` and `reward_ledger` append-only immutability MUST NOT be weakened, and historical rows MUST NOT be rewritten.

---

## 1. Track A Privacy Hardening Completed (Baseline Update)

**[Implemented & Verified in Track A]**
1. **Closed all 3 direct `Event(...)` bypasses:** `app/database.py` (`bootstrap_production_database`, `transfer_space_ownership`) and `scripts/migrate_user_identities.py` (`migrate_user_subject`) now emit exclusively through `emit_event(...)`.
2. **Removed cleartext emails & external subject IDs from new ownership/identity events:** Added strict `ConfigDict(extra="forbid")` Pydantic payload schemas in `app/schemas/events.py` (`SpaceOwnershipInitializedPayload`, `SpaceOwnershipTransferredPayload`, `UserSubjectMigratedPayload`) and updated `app/api/spaces.py:create_empty_space` to emit `owner_user_id` instead of `owner_subject_id`.
3. **Extended `PII_KEY_PATTERNS`:** Added `subject_id`, `owner_subject`, `actor_subject`, and `user_subject` in `app/services/event_service.py` so legacy historical events containing those keys are also redacted on read via `GET /events`.
4. **Hardened static AST audit (`tests/test_phase3_infra_and_pii.py`):** Now scans both `app/` and `scripts/`, forbids direct `Event(...)` instantiation outside `app/services/event_service.py`, detects aliased/attribute `emit_event` calls, and recursively inspects nested `ast.Dict` literals.
   - **Honest Limitation:** AST inspection and key-based redaction are **defense-in-depth guardrails**, NOT comprehensive privacy protection (they cannot inspect free-text values or dynamically constructed dicts).

---

## 2. Precise Privacy Terminology & Limitations (`D5` Revised)

**[Proposal]** Do **NOT** claim full GDPR compliance from technical tombstoning alone. Distinguish seven distinct concepts clearly:

| Concept | Technical Meaning in PRP | What It Achieves / Does NOT Achieve |
|---|---|---|
| **Pseudonymization** | Storing internal UUIDs (`actor_id`, `profile_id`) instead of names/emails in `events`/`reward_ledger`. | Reduces casual exposure, **but remains personal data under GDPR** (Art. 4(5)) while mapping tables exist. |
| **Anonymization** | Irreversibly destroying the mapping (`display_name = NULL`, `user_account` erased) with zero residual re-identification path. | True anonymization is **NOT guaranteed** if free-text fields in legacy `events`/`reward_ledger` or active backups still name the person! |
| **Data Minimization** | Collecting only `display_name` + `profile_kind` (omitting DOB, phone, address, medical/allergy data) and hiding `email` from non-`OWNER` roles (`OD-08`). | Primary preventive control (GDPR Art. 5(1)(c)). |
| **Access Revocation** | Setting `SpaceMembership.status = 'REVOKED'`. | Immediately blocks Space API access (`404`); does **not** erase personal data. |
| **Profile Erasure** | Scrubbing `MemberProfile` PII (`display_name = NULL`, `status = 'ERASED'`, `membership_id = NULL`). | Removes Space-local profile PII while preserving immutable history; does **not** delete `UserAccount` or other Spaces' profiles. |
| **Account Deletion** | Revoking all `SpaceMembership`s, severing `user_account_id = NULL`, deleting/scrubbing `UserAccount`. | Terminates instance-level authentication identity; linked profile erasure follows `OD-05`. |
| **Data Retention** | Bounded lifetime for backups (`BACKUP_RETENTION_DAYS=14`), logs, and expired guests (`OD-20`). | Necessary operational complement to erasure; erased PII ages out of backups over the retention window. |

---

## 3. Six Personal-Data Surfaces Requiring Explicit Policy (`OD-06`, `OD-17`, `OD-20`)

| Surface | Verified Current State | Proposed Strategy |
|---|---|---|
| **1. Legacy `events.payload`** | Pre-Track-A rows may hold `owner_email`/`email`/`owner_subject_id`; read-masked by `sanitize_payload()` in `app/api/events.py:225`. | Never mutate historical `events`; read-time redaction masks keys; document in retention assessment (`OD-20`). |
| **2. `reward_ledger.reason` (`OD-17`)** | Free-text `String(255)` (`app/models/tasks.py:320`, e.g., `"Ice cream for Anna"`). Currently ORM-only append-only (zero DB triggers). | **Before** adding immutable DB triggers on `reward_ledger`, evaluate structured `reason_code` (`TASK_COMPLETED`, `QUEST_CLAIMED`, `REWARD_REDEEMED`) + optional non-PII `reason_context` (`OD-17`, `PPL-032`). |
| **3. Domain Free-Text in `events`** | `notes`, `reason`, `original_filename`, `title`, `description` across 59 `emit_event` sites (`OD-06`). | Strict zero-free-text allowlist on all new People/Membership events; evaluate stopping duplication of `reason`/`notes`/`original_filename` into future non-People `events`. |
| **4. Uploaded Media (`MediaAttachment`)** | EXIF/GPS stripped (`media_service.py`); photos stored in `StorageBackend` (`/data/uploads`). | No profile avatars in Foundations; document that household item photos may incidentally depict people and are Space-owned. |
| **5. Backups (`scripts/backup_db.sh`)** | Validated `.dump` + `prp_uploads_*.tar.gz` retained for `14` days (`BACKUP_RETENTION_DAYS`). | Bounded retention window (`OD-20`); document transparently that erased data ages out of backups after retention expiry. |
| **6. Application Logs & Exports** | Simple self-service JSON export (`Operation 7`) covers structured DB records. | **Separate** simple product JSON export from a full formal DSAR/erasure process (which also covers operator logs, backups, and manual review of free-text fields). |

---

## 4. Historical Actor Resolution Rules for Linking, Unlinking & Relinking (`OD-18`)

**[Proposal]** A critical privacy & audit integrity edge case:
- Suppose `SpaceMembership M1` (Person A) authored 50 historical `Event`s (`actor_id = M1`).
- Later, `MemberProfile P1` is unlinked from `M1` — or suppose an admin links `M1` to a different profile `P2`!
- **Hard Invariant:** Historical actions authored by `M1` MUST **NEVER** be silently re-attributed to a different person's `display_name`!
- **Proposed Resolution Rules (`OD-18`):**
  1. `SpaceMembership` is permanently bound to at most ONE human over its lifetime — once `M1` is unlinked from `P1` (or `REVOKED`), **`M1` MUST NOT be relinked to a different `MemberProfile`** (`P2`)! (Re-granting access to the same human reactivates `M1` and re-links `P1` only if `P1` was never linked to another membership, or creates a new `SpaceMembership` if a different account.)
  2. At read time, `Event.actor_id` (`M1`) resolves:
     - If `M1` is currently linked to an `ACTIVE` or `ARCHIVED` `MemberProfile P1` -> display `P1.display_name`.
     - If `M1` is unlinked, `REVOKED` without active link, or linked to an `ERASED` profile -> display localized fallback **`"Former member"` / `"Tidligere medlem"`**.

---

## 5. Proposed Allowlist Event Payload Contracts (People & Membership Events)

**[Proposal]** Every future People & Membership event MUST validate against a Pydantic `ConfigDict(extra="forbid")` allowlist schema (UUIDs, closed enums, booleans, ISO timestamps, and changed field-name lists ONLY — zero `display_name`, `email`, raw `subject_id`, or free-text):

| Event Type | `actor_id` | Allowed Payload Fields |
|---|---|---|
| `MEMBER_PROFILE_CREATED` | Caller `SpaceMembership.id` | `profile_id`, `profile_kind`, `has_membership`, `expires_at` |
| `MEMBER_PROFILE_UPDATED` | Caller `SpaceMembership.id` | `profile_id`, `changed_fields` (enum field names only) |
| `MEMBER_PROFILE_LINKED` | Caller `SpaceMembership.id` | `profile_id`, `membership_id`, `link_method` |
| `MEMBER_PROFILE_UNLINKED` | Caller `SpaceMembership.id` | `profile_id`, `previous_membership_id`, `reason_code` |
| `MEMBER_PROFILE_ARCHIVED` | Caller `SpaceMembership.id` | `profile_id`, `previous_status` |
| `MEMBER_PROFILE_RESTORED` | Caller `SpaceMembership.id` | `profile_id`, `previous_status`, `expires_at` |
| `MEMBER_PROFILE_ERASED` | Caller `SpaceMembership.id` | `profile_id`, `erasure_scope`, `cleared_fields` |
| `SPACE_MEMBERSHIP_GRANTED` | Caller `SpaceMembership.id` | `membership_id`, `role_id`, `role_name` |
| `SPACE_MEMBERSHIP_ROLE_CHANGED` | Caller `SpaceMembership.id` | `membership_id`, `previous_role_id`, `new_role_id`, `previous_role_name`, `new_role_name` |
| `SPACE_MEMBERSHIP_REVOKED` | Caller `SpaceMembership.id` | `membership_id`, `previous_role_name`, `reason_code` |
