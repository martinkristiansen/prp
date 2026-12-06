#!/bin/sh
# Repeatable PostgreSQL Restore Verification Script for Personal Resource Planner (PRP)
# Restores a PRP backup archive (.dump custom format or legacy .sql.gz) into a DISPOSABLE
# PostgreSQL database and verifies schema tables, row counts, and append-only Event triggers.
#
# FAIL-CLOSED SAFETY: Refuses to run unless VERIFY_PG_DB contains 'test', 'verify', or 'restore'.
# NEVER point this script at a live production database.
set -eu

BACKUP_FILE="${1:-}"
if [ -z "${BACKUP_FILE}" ] || [ ! -f "${BACKUP_FILE}" ]; then
    echo "Usage: $0 <path-to-backup.dump|backup.sql.gz>" >&2
    exit 2
fi

VERIFY_PG_HOST="${VERIFY_PG_HOST:-localhost}"
VERIFY_PG_PORT="${VERIFY_PG_PORT:-5432}"
VERIFY_PG_USER="${VERIFY_PG_USER:-prp_test}"
VERIFY_PG_PASSWORD="${VERIFY_PG_PASSWORD:-}"
VERIFY_PG_DB="${VERIFY_PG_DB:-prp_restore_verify_db}"

case "${VERIFY_PG_DB}" in
    *test*|*verify*|*restore*) ;;
    *)
        echo "[PRP Restore Verify] FATAL SAFETY REFUSAL: Target database '${VERIFY_PG_DB}' does not look like a disposable test/verify/restore database." >&2
        exit 3
        ;;
esac

export PGPASSWORD="${VERIFY_PG_PASSWORD}"

echo "[PRP Restore Verify] Target disposable DB: ${VERIFY_PG_USER}@${VERIFY_PG_HOST}:${VERIFY_PG_PORT}/${VERIFY_PG_DB}"

case "${BACKUP_FILE}" in
    *.dump)
        echo "[PRP Restore Verify] Validating custom-format dump TOC..."
        pg_restore --list "${BACKUP_FILE}" > /dev/null
        echo "[PRP Restore Verify] Restoring custom-format dump..."
        pg_restore \
            -h "${VERIFY_PG_HOST}" \
            -p "${VERIFY_PG_PORT}" \
            -U "${VERIFY_PG_USER}" \
            -d "${VERIFY_PG_DB}" \
            --clean --if-exists --no-owner --no-acl \
            "${BACKUP_FILE}"
        ;;
    *.sql.gz)
        echo "[PRP Restore Verify] Validating legacy gzip archive..."
        gzip -t "${BACKUP_FILE}"
        echo "[PRP Restore Verify] Restoring legacy plain-SQL gzip dump..."
        gunzip -c "${BACKUP_FILE}" | psql \
            -h "${VERIFY_PG_HOST}" \
            -p "${VERIFY_PG_PORT}" \
            -U "${VERIFY_PG_USER}" \
            -d "${VERIFY_PG_DB}" \
            -v ON_ERROR_STOP=1 > /dev/null
        ;;
    *)
        echo "[PRP Restore Verify] Unsupported backup format: ${BACKUP_FILE} (expected .dump or .sql.gz)" >&2
        exit 2
        ;;
esac

echo "[PRP Restore Verify] Checking core tables and row counts..."
psql -h "${VERIFY_PG_HOST}" -p "${VERIFY_PG_PORT}" -U "${VERIFY_PG_USER}" -d "${VERIFY_PG_DB}" \
    -v ON_ERROR_STOP=1 -tAc "
    SELECT 'spaces=' || COUNT(*) FROM spaces;
    SELECT 'users=' || COUNT(*) FROM users;
    SELECT 'user_accounts=' || COUNT(*) FROM user_accounts;
    SELECT 'space_memberships=' || COUNT(*) FROM space_memberships;
    SELECT 'member_profiles=' || COUNT(*) FROM member_profiles;
    SELECT 'events=' || COUNT(*) FROM events;
    SELECT 'items=' || COUNT(*) FROM items;
    SELECT 'reward_ledger=' || COUNT(*) FROM reward_ledger;
    SELECT 'space_modules=' || COUNT(*) FROM space_modules;
"

echo "[PRP Restore Verify] Verifying append-only Event immutability trigger on restored database..."
TRIGGER_COUNT="$(psql -h "${VERIFY_PG_HOST}" -p "${VERIFY_PG_PORT}" -U "${VERIFY_PG_USER}" -d "${VERIFY_PG_DB}" \
    -v ON_ERROR_STOP=1 -tAc "SELECT COUNT(*) FROM pg_trigger WHERE tgname = 'prevent_event_update_delete' AND NOT tgisinternal;")"

if [ "${TRIGGER_COUNT}" -lt 1 ]; then
    echo "[PRP Restore Verify] FAIL: prevent_event_update_delete trigger missing after restore!" >&2
    exit 1
fi

echo "[PRP Restore Verify] Verifying append-only RewardLedger immutability trigger on restored database..."
LEDGER_TRIGGER_COUNT="$(psql -h "${VERIFY_PG_HOST}" -p "${VERIFY_PG_PORT}" -U "${VERIFY_PG_USER}" -d "${VERIFY_PG_DB}" \
    -v ON_ERROR_STOP=1 -tAc "SELECT COUNT(*) FROM pg_trigger WHERE tgname = 'prevent_reward_ledger_update_delete' AND NOT tgisinternal;")"

if [ "${LEDGER_TRIGGER_COUNT}" -lt 1 ]; then
    echo "[PRP Restore Verify] FAIL: prevent_reward_ledger_update_delete trigger missing after restore!" >&2
    exit 1
fi

echo "[PRP Restore Verify] PASS: Restore integrity, core tables, and Event + RewardLedger immutability triggers verified."
