#!/bin/sh
set -eu

BACKUP_DIR="/backups"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
INTERVAL_SECONDS="${BACKUP_INTERVAL_SECONDS:-86400}"

mkdir -p "${BACKUP_DIR}"

echo "[PRP Backup] Automated PostgreSQL backup service started (retention=${RETENTION_DAYS} days, interval=${INTERVAL_SECONDS}s)."

while true; do
    TIMESTAMP="$(date -u +"%Y%m%dT%H%M%SZ")"
    BACKUP_FILE="${BACKUP_DIR}/prp_${POSTGRES_DB:-prp_db}_${TIMESTAMP}.sql.gz"

    echo "[PRP Backup] Creating compressed database dump: ${BACKUP_FILE}..."
    if PGPASSWORD="${POSTGRES_PASSWORD}" pg_dump \
        -h "${POSTGRES_HOST:-postgres}" \
        -U "${POSTGRES_USER:-postgres}" \
        -d "${POSTGRES_DB:-prp_db}" \
        --no-owner --no-acl | gzip -9 > "${BACKUP_FILE}.tmp"; then
        mv "${BACKUP_FILE}.tmp" "${BACKUP_FILE}"
        echo "[PRP Backup] Backup completed successfully: ${BACKUP_FILE}"
    else
        rm -f "${BACKUP_FILE}.tmp"
        echo "[PRP Backup Error] pg_dump failed at ${TIMESTAMP}" >&2
    fi

    # Prune backups older than RETENTION_DAYS
    find "${BACKUP_DIR}" -name "prp_*.sql.gz" -type f -mtime +"${RETENTION_DAYS}" -delete

    sleep "${INTERVAL_SECONDS}"
done
