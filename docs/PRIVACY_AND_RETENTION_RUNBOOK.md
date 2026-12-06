# Privacy, Erasure & Backup Retention Runbook (`PPL-046`, `OD-20`)

**Status:** Active Operational Guide (Updated post-`STAB-01`, 2026-12-06)
**Scope:** Clarifies the boundary between PRP's self-service product export/erasure tools and formal GDPR Data Subject Access Request (DSAR) / backup-retention obligations.

---

## 1. Self-Service Export vs. Formal GDPR DSAR

| Capability | Self-Service Product Export (`GET /api/spaces/<id>/people/<profile_id>/export`) | Formal GDPR DSAR / Full Instance Audit |
| --- | --- | --- |
| **Audience** | Space `OWNER` or the linked `MemberProfile` owner | Instance operator / data controller |
| **Data included** | Single `MemberProfile` metadata, linked `SpaceMembership` role/status, assigned `TaskInstance`s, and `RewardLedger` entries | Cross-Space `UserAccount` metadata, proxy/IdP logs, uploaded media (`prp_uploads_data`), shared free-text notes |
| **Other members' PII** | Strictly excluded | Must be manually redacted before disclosure |
| **Authority check** | Enforced server-side (`403` for non-`OWNER` requesting another member) | Out-of-band operator process |

---

## 2. Profile Erasure (`POST /api/spaces/<id>/people/<profile_id>/erase`)

When a `MemberProfile` is erased (by an `OWNER` or by the linked member themselves, including `VIEWER` self-erasure):
1. **Immediate Space-local PII scrubbing (`DEC-003`):** `display_name`, `household_role`, `expires_at`, and `membership_id` are set to `NULL`, `eligible_for_rotation` is set to `FALSE`, `status` transitions irreversibly to `'ERASED'`, and `erased_at` is recorded. Repeat calls are idempotent (`200 OK`). Linked `GUEST` memberships and self-erased memberships are revoked automatically (guarded by effective last-`OWNER` `409 Conflict`).
2. **Synchronous cross-module cleanup (`ProfileLifecycleHook`):** Pending/open `TaskInstance` assignments and `TaskDefinition` default/last assignee pointers are cleared inside the **same database transaction** (even if the `tasks` module is currently disabled).
3. **Append-only integrity & zero free-text PII (`DEC-005`):** Historical `events` and `reward_ledger` rows are **never rewritten or deleted**. New writes to `events.payload` and `reward_ledger.reason` emit only pseudonymous UUIDs and structured `reason_code`s (user free text is stripped). In the UI (`ActivityFeed`, `RewardsPanel`), erased profiles resolve cleanly to **`"Former member"`** / **`"Tidligere medlem"`**.
4. **Global Account Deletion (`DELETE /api/auth/account`):** Authenticated `UserAccount`s — including accounts with zero active Space memberships (`BUG-012`) — can self-delete globally (with strict boolean payload validation `{"erase_linked_profiles": true|false}`), subject to effective sole-`OWNER` protection across all Spaces.

---

## 3. Legacy Events, Free-Text, Media & Backup Retention

- **Pre-Track-A legacy `events`:** Historical `events` created before Track A may contain masked or legacy keys; read-time redaction (`app/services/event_service.py`) protects responses without violating the append-only invariant.
- **Shared household free-text & uploaded photos:** User-authored titles, notes, or uploaded images (`media_attachments`) may incidentally mention household members; operators handling formal erasure requests should review shared free-text and photos separately.
- **Backup retention window (`BACKUP_RETENTION_DAYS`):** Database dumps (`.dump`) and paired uploaded-media archives (`prp_uploads_<ts>.tar.gz`) produced by `scripts/backup_db.sh` are retained for **`14` days** by default (`BACKUP_RETENTION_DAYS=14`). Erased data persists inside historical backup snapshots until those archives age out naturally. If a restore from a pre-erasure backup is ever required, operators must re-apply recorded erasures afterward.
