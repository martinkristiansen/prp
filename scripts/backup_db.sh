#!/bin/sh
# Automated PostgreSQL + Uploaded Media Backup Utility for Personal Resource Planner (PRP)
# - Uses single-process pg_dump custom format (-Fc -Z 9) so dump errors are NEVER masked by pipes.
# - Validates every DB dump with `pg_restore --list` and every media archive with `tar -tzf`
#   before atomically publishing to BACKUP_DIR.
# - Never prunes existing valid backups after a failed backup run.
# - Writes `.last_success_epoch` (on full success only) and `.last_status.json` for healthchecks.
# - Supports one-shot execution via `--once` or `BACKUP_RUN_ONCE=1`.
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
INTERVAL_SECONDS="${BACKUP_INTERVAL_SECONDS:-86400}"
BACKUP_MEDIA_DIR="${BACKUP_MEDIA_DIR:-/data/uploads}"
BACKUP_MEDIA_REQUIRED="${BACKUP_MEDIA_REQUIRED:-1}"
DB_NAME="${POSTGRES_DB:-prp_db}"
DB_HOST="${POSTGRES_HOST:-postgres}"
DB_PORT="${POSTGRES_PORT:-5432}"
DB_USER="${POSTGRES_USER:-postgres}"

RUN_ONCE="${BACKUP_RUN_ONCE:-0}"
for arg in "$@"; do
    case "${arg}" in
        --once) RUN_ONCE="1" ;;
        *)
            echo "[PRP Backup Error] Unknown argument: ${arg}" >&2
            exit 2
            ;;
    esac
done

mkdir -p "${BACKUP_DIR}"

write_status_json() {
    _status="$1"
    _ts="$2"
    _db_file="$3"
    _media_file="$4"
    _err="$5"
    _tmp_status="${BACKUP_DIR}/.tmp_last_status.json"
    printf '{"status":"%s","timestamp":"%s","db_file":"%s","media_file":"%s","error":"%s"}\n' \
        "${_status}" "${_ts}" "${_db_file}" "${_media_file}" "${_err}" > "${_tmp_status}"
    mv "${_tmp_status}" "${BACKUP_DIR}/.last_status.json"
}

run_backup_once() {
    TIMESTAMP="$(date -u +"%Y%m%dT%H%M%SZ")"
    EPOCH_NOW="$(date -u +"%s")"
    DB_BASENAME="prp_${DB_NAME}_${TIMESTAMP}.dump"
    DB_FILE="${BACKUP_DIR}/${DB_BASENAME}"
    TMP_DB_FILE="${BACKUP_DIR}/.tmp_${DB_BASENAME}"

    MEDIA_BASENAME=""
    MEDIA_FILE=""
    TMP_MEDIA_FILE=""

    rm -f "${TMP_DB_FILE}"

    echo "[PRP Backup] Creating PostgreSQL custom-format dump: ${DB_FILE}..."
    if ! PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_dump \
        -h "${DB_HOST}" \
        -p "${DB_PORT}" \
        -U "${DB_USER}" \
        -d "${DB_NAME}" \
        -Fc -Z 9 \
        --no-owner --no-acl \
        -f "${TMP_DB_FILE}"; then
        rm -f "${TMP_DB_FILE}"
        echo "[PRP Backup Error] pg_dump failed at ${TIMESTAMP}" >&2
        write_status_json "failed" "${TIMESTAMP}" "" "" "pg_dump_failed"
        return 1
    fi

    if [ ! -s "${TMP_DB_FILE}" ]; then
        rm -f "${TMP_DB_FILE}"
        echo "[PRP Backup Error] pg_dump produced an empty archive at ${TIMESTAMP}" >&2
        write_status_json "failed" "${TIMESTAMP}" "" "" "empty_db_dump"
        return 1
    fi

    if ! pg_restore --list "${TMP_DB_FILE}" > /dev/null 2>&1; then
        rm -f "${TMP_DB_FILE}"
        echo "[PRP Backup Error] pg_restore TOC validation failed at ${TIMESTAMP}" >&2
        write_status_json "failed" "${TIMESTAMP}" "" "" "db_dump_validation_failed"
        return 1
    fi

    # Paired media backup (fail-closed when BACKUP_MEDIA_REQUIRED=1 and BACKUP_MEDIA_DIR is missing)
    if [ -n "${BACKUP_MEDIA_DIR}" ] && [ ! -d "${BACKUP_MEDIA_DIR}" ]; then
        if [ "${BACKUP_MEDIA_REQUIRED}" = "1" ]; then
            rm -f "${TMP_DB_FILE}"
            echo "[PRP Backup Error] Required media directory '${BACKUP_MEDIA_DIR}' does not exist at ${TIMESTAMP}" >&2
            write_status_json "failed" "${TIMESTAMP}" "" "" "media_dir_missing"
            return 1
        fi
    fi

    if [ -n "${BACKUP_MEDIA_DIR}" ] && [ -d "${BACKUP_MEDIA_DIR}" ]; then
        MEDIA_BASENAME="prp_uploads_${TIMESTAMP}.tar.gz"
        MEDIA_FILE="${BACKUP_DIR}/${MEDIA_BASENAME}"
        TMP_MEDIA_FILE="${BACKUP_DIR}/.tmp_${MEDIA_BASENAME}"
        rm -f "${TMP_MEDIA_FILE}"

        echo "[PRP Backup] Archiving uploaded media from ${BACKUP_MEDIA_DIR}: ${MEDIA_FILE}..."
        if ! tar -czf "${TMP_MEDIA_FILE}" -C "${BACKUP_MEDIA_DIR}" .; then
            rm -f "${TMP_DB_FILE}" "${TMP_MEDIA_FILE}"
            echo "[PRP Backup Error] Media archive creation failed at ${TIMESTAMP}" >&2
            write_status_json "failed" "${TIMESTAMP}" "" "" "media_archive_failed"
            return 1
        fi

        if ! tar -tzf "${TMP_MEDIA_FILE}" > /dev/null 2>&1; then
            rm -f "${TMP_DB_FILE}" "${TMP_MEDIA_FILE}"
            echo "[PRP Backup Error] Media archive validation failed at ${TIMESTAMP}" >&2
            write_status_json "failed" "${TIMESTAMP}" "" "" "media_validation_failed"
            return 1
        fi
    fi

    # Atomic publish ONLY after all validations succeed
    mv "${TMP_DB_FILE}" "${DB_FILE}"
    if [ -n "${TMP_MEDIA_FILE}" ] && [ -f "${TMP_MEDIA_FILE}" ]; then
        mv "${TMP_MEDIA_FILE}" "${MEDIA_FILE}"
    fi

    # Record last-success markers atomically
    _tmp_epoch="${BACKUP_DIR}/.tmp_last_success_epoch"
    printf '%s\n' "${EPOCH_NOW}" > "${_tmp_epoch}"
    mv "${_tmp_epoch}" "${BACKUP_DIR}/.last_success_epoch"
    write_status_json "ok" "${TIMESTAMP}" "${DB_BASENAME}" "${MEDIA_BASENAME}" ""

    echo "[PRP Backup] Backup completed and validated: db=${DB_BASENAME} media=${MEDIA_BASENAME:-skipped}"

    # Prune old backups ONLY after a verified successful backup
    find "${BACKUP_DIR}" -maxdepth 1 -type f \( -name "prp_*.dump" -o -name "prp_*.sql.gz" -o -name "prp_uploads_*.tar.gz" \) -mtime +"${RETENTION_DAYS}" -delete
    return 0
}

if [ "${RUN_ONCE}" = "1" ]; then
    run_backup_once
    exit $?
fi

echo "[PRP Backup] Automated PostgreSQL + media backup service started (retention=${RETENTION_DAYS} days, interval=${INTERVAL_SECONDS}s)."
while true; do
    if ! run_backup_once; then
        echo "[PRP Backup Warning] Backup cycle failed; previous valid backups were preserved (no pruning performed)." >&2
    fi
    sleep "${INTERVAL_SECONDS}"
done
