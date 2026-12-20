#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ]; then
    echo "Usage: $0 <path-to-dump-file>" >&2
    exit 1
fi

DUMP_FILE="$1"
POSTGRES_DB="${POSTGRES_DB:-trippulse}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"

echo "Restoring PostgreSQL database '${POSTGRES_DB}' from ${DUMP_FILE}..."
pg_restore -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --clean --if-exists "${DUMP_FILE}"
echo "Restore completed successfully."
