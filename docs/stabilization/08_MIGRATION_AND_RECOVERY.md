# PRP Platform Integrity Release — Migration, Backup & Recovery Analysis

**Epic:** `STAB-01`  
**Status:** WP-00 Audit Complete (PG16 Runtime Verification Scheduled for WP-07)  
**Related Findings:** `RISK-003`, `TECH-003`, `DISC-013`, `DISC-015`  
**Related Governance:** `ADR-0004` (`D6`, `OD-10`, `OD-12`, `OD-13`, `OD-20`), `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md`

---

## 1. Complete Alembic Revision History (`001`–`015`)

All 15 revision IDs are `<= 28` characters (compatible with PostgreSQL `alembic_version.version_num VARCHAR(32)` after commit `424b283`).

| Rev | File | Summary |
|---|---|---|
| `001` | `001_initial_schema.py` | Core `spaces`, `roles`, `users`, `events`, `containers`, `items`; PG-only `prevent_event_update_delete` trigger (`:109-125`). |
| `002` | `002_add_user_subject_id.py` | `users.subject_id`, `ix_users_subject_id`, `uq_space_user_subject (space_id, subject_id)`. |
| `003` | `003_strengthen_data_integrity.py` | `uq_space_role_name`, `ix_events_space_id_timestamp`, `ck_items_quantity_non_negative`, PG `prevent_event_truncate` trigger (`:45-51`). |
| `004`–`009` | `004`..`009` | Tasks + `reward_ledger`, procurement, item templates, food lifecycle, recipes/meal plans, media attachments (actor/creator FKs -> `users.id`). |
| `010` | `010_space_modules.py` | `space_modules` registry + idempotent backfill. |
| `011` | `011_identity_and_people_foundations.py` | Creates `user_accounts`, `space_memberships`, `member_profiles` with composite Space-scoped FKs; adds nullable `*_profile_id` and `reward_ledger.reason_code`. |
| `012` | `012_backfill_identity_and_people.py` | Idempotent backfill from `users` -> `user_accounts` / `space_memberships` (`id = users.id`) / `member_profiles`, plus task & reward profile IDs. `downgrade()` is a `pass` no-op (`:312-314`). |
| `013` | `013_passive_rewards.py` | Makes `reward_ledger.member_id` nullable; adds `ck_reward_ledger_target_present` and `idx_reward_ledger_profile`. |
| `014` | `014_ledger_triggers_relink.py` | Adds nullable `space_memberships.original_profile_id` (no FK, no unique index); installs `reward_ledger` append-only triggers (PG: `UPDATE/DELETE` + `TRUNCATE`; SQLite: `UPDATE` + `DELETE`). |
| `015` | `015_drop_legacy_users.py` | Drops `reward_ledger` triggers (`:147`), runs safety-net backfill (`:149-220`), repoints `events.actor_id` to composite `(space_id, actor_id) -> space_memberships(space_id, id)` (`:222-248`) and 6 creator FKs to `space_memberships(id)` (`:250-276`), drops legacy columns & sets `reward_ledger.member_profile_id NOT NULL` (`:278-359`), reinstalls `reward_ledger` triggers (`:361`), drops `users` (`:364-366`). |

---

## 2. Verified Migration & Upgrade Hazards (`RISK-003`)

### 2.1 Zero-Soak Automatic `011 -> 015` Execution (`OD-13` Violation)
- `scripts/entrypoint.prod.sh:48` executes `alembic upgrade head` automatically on every container boot.
- `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md:174-181` instructs operators to update via `git pull && docker compose -f docker-compose.prod.yml up -d --build` without a maintenance-window backup, pre-flight audit, or soak gate.
- Because `015_drop_legacy_users.py` is already `head` (`f9860ef`), any pre-`011` database upgraded via the runbook immediately drops `users` and all legacy columns in one pass without the `OD-13` soak period.

### 2.2 Broken Pre-Flight Audit Script (`PPL-010`) Against Pre-`011` Databases
- `app/services/identity_service.py:220-336` (`audit_legacy_identities`, invoked by `scripts/migrate_user_identities.py --audit-preflight --strict`) was rewritten in `f9860ef` to query `UserAccount`, `SpaceMembership`, and `MemberProfile`.
- On any pre-`011` database, running the mandatory pre-flight audit crashes immediately with `UndefinedTable`.

### 2.3 Dirty-Data Upgrade Crash Paths (`012` -> `015`)
1. **Cross-space `users.role_id` skip in `012` -> hard crash in `015`:** `012:184-186` skips creating `space_memberships`/`member_profiles` for any legacy user with a cross-space `role_id`; `015:241-276, 354-359` then crashes with `ForeignKeyViolation` or `NotNullViolation`.
2. **Cross-space `events.actor_id`:** `015:241-248` adds composite FK `fk_events_space_actor (space_id, actor_id)`, which crashes if any historical event references a user from another Space.
3. **Unlinked `reward_ledger` or `task_*` rows:** `015:151-219` joins only currently linked `mp.membership_id` and does not fall back to `space_memberships.original_profile_id`. Unlinked rows cause `NotNullViolation` on `reward_ledger.member_profile_id` (`015:354-359`) or silently lose task assignments when `015:281-321` drops legacy columns.
4. **Whitespace-colliding `subject_id` in `012`:** `012:180` `.strip()`s `subject_id`, collapsing `"sub1"` and `" sub1 "` into one `UserAccount` and crashing `012:237` on `uq_space_memberships_space_account`.
5. **SQLite UUID formatting mismatch:** `012:239` stores 32-char hex UUIDs on SQLite while raw SQL in `015:155-220` compares strings without `_to_uuid()` normalization; also `migrations/env.py` does not enable `PRAGMA foreign_keys=ON` for SQLite.

### 2.4 Append-Only Trigger Behavior
- PostgreSQL `events` triggers (`001:109-125`, `003:45-51`) remain intact during `015` (`ALTER TABLE` constraint updates do not fire row triggers).
- SQLite `events` triggers are only installed during `015:237` (not `001`), and `batch_alter_table(..., recreate="always")` drops and explicitly recreates them.
- `reward_ledger` triggers (`014`) are temporarily dropped at `015:147` (and `015:408` in downgrade) so `UPDATE reward_ledger` can run, then reinstalled at `015:361` (`015:452`).

---

## 3. Why Alembic Downgrade Is NOT a Safe Rollback Strategy

1. **Irreversible Passive-Reward Boundary (`013_passive_rewards`):** Once any passive `MemberProfile` (`membership_id IS NULL`) earns or redeems points, `reward_ledger` contains rows unrepresentable in `users`-based schemas. `013.downgrade()` (`013:65-69`, `nullable=False`) **hard-fails** with `NotNullViolation`.
2. **`015.downgrade()` Security Regression (`015:391-405`):** Re-inserts **ALL** `space_memberships` rows into recreated `users` (which has no `status` column), **silently re-granting access to `REVOKED` memberships and `SUSPENDED` accounts** without any refusal guard!
3. **`015.downgrade()` Silent Task Assignment Wipe (`015:455-472`):** Re-creates `task_instances.assigned_to`, `task_definitions.default_assignee_id`, and `last_assigned_member_id` as `NULL` without backfilling them — permanently losing all task assignments.
4. **`015.downgrade()` Multi-Provider Crash (`015:387, 394-404`):** Crashes on `uq_space_user_subject (space_id, subject_id)` if two `UserAccount`s share a `subject_id` under different `identity_provider`s in the same Space.

**Supported Rollback Policy (`DEC-008`):** Alembic downgrade past `013_passive_rewards` / `015_drop_legacy_users` is **unsupported**. The sole supported rollback procedure is **verified pre-upgrade backup and full database + media restore** (see Section 5). In `WP-07`, unsafe downgrades will be converted to explicit fail-closed refusals.

---

## 4. Backup, Restore & Production Operational Gaps

| Component | Exact Reference | Verified Gap |
|---|---|---|
| `scripts/backup_db.sh` | `:88-108` | Silently skips media backup (`media=skipped`) if `BACKUP_MEDIA_DIR` is missing/misconfigured instead of failing closed. |
| `scripts/verify_restore.sh` | `:51-56, 78-93` | Checks `prevent_event_update_delete` & `prevent_reward_ledger_update_delete` existence in `pg_trigger`, but omits `*_truncate` triggers, `alembic_version`, negative DML trigger enforcement tests, and paired media archive verification. Legacy `.sql.gz` pipe lacks `pipefail`. |
| `docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md` | `:14, 174-181, 208-219` | Line 208 media restore uses unpinned `alpine` as `root:root` without `chown -R 10001:10001 /data` (breaking `prp-app` `USER prp` `uid=10001` from `Dockerfile:37-38, 60`); line 14 contradicts `.dump` format; lines 174-181 omit `OD-13` maintenance-window backup/audit. |
| `docker-compose.prod.yml` & `.env*.example` | `docker-compose.prod.yml:32-51` | Omit `PRP_IDENTITY_PROVIDER` completely (silent `"proxy-default"` fallback -> future provider rename locks out all accounts with `401`). |
| `app/database.py` | `:53, 47-48, 204, 215, 313` | `bootstrap_production_database` calls `Base.metadata.create_all(engine)` (risks un-stamped schema if run before `alembic upgrade head`); still synthesizes `@prp.local` emails; `transfer_ownership` ignores `admin_actor_subject`; `bootstrap_prod.py:48-54` discards `--name`. |
| `.github/workflows/ci.yml` | `:77-83` | Runs `alembic upgrade head && alembic check` on an **empty** PG16 DB only — zero populated `010 -> head` PG16 migration test. |

---

## 5. Supported Maintenance-Window Upgrade & Backup/Restore Rollback Procedure

1. **Stop `prp-app`** (brief maintenance window, `OD-13` Option B) so no writes occur during backup/migration.
2. **Capture verified backup** (`scripts/backup_db.sh`) producing custom-format `.dump` + paired media `.tar.gz` and verify via `scripts/verify_restore.sh` against a disposable `*_restore_test` database.
3. **Run pre-flight audit** (`python scripts/migrate_user_identities.py --audit-preflight --strict`, restored in `WP-07` to support pre-`011` DBs) and resolve any reported anomalies before upgrading.
4. **Confirm `PRP_IDENTITY_PROVIDER`** is explicitly configured and matches existing `user_accounts.identity_provider`.
5. **Run `alembic upgrade head`** and verify row counts, `alembic_version`, and append-only triggers.
6. **Start `prp-app`** and verify `/health` and smoke tests.
7. **Rollback (if upgrade or post-upgrade verification fails):** Stop `prp-app`, drop/recreate the target PostgreSQL database, restore the pre-upgrade `.dump` via `pg_restore`, restore the paired media tarball with `chown -R 10001:10001 /data`, deploy the previous container image tag, and verify `/health`.
