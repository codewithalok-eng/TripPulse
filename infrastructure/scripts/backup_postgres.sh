#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
POSTGRES_DB="${POSTGRES_DB:-trippulse}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
TARGET_FILE="${BACKUP_DIR}/trippulse_${TIMESTAMP}.dump"

mkdir -p "${BACKUP_DIR}"
echo "Creating PostgreSQL custom-format backup at ${TARGET_FILE}..."
pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -Fc -f "${TARGET_FILE}"

echo "Pruning backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -type f -name "trippulse_*.dump" -mtime "+${RETENTION_DAYS}" -delete

echo "Backup completed successfully."
