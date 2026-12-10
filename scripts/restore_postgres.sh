#!/usr/bin/env bash
# Restore a backup produced by backup_postgres.sh.  Usage: restore_postgres.sh <file.sql.gz>
set -Eeuo pipefail

FILE="${1:?usage: $0 <backup.sql.gz>}"
COMPOSE_DIR="${COMPOSE_DIR:-/opt/opspulse}"

[[ -f "${FILE}" ]] || { echo "no such file: ${FILE}" >&2; exit 1; }
if [[ -f "${FILE}.sha256" ]]; then
  sha256sum -c "${FILE}.sha256"
fi
gzip -t "${FILE}"

read -r -p "This OVERWRITES the live database with ${FILE}. Type 'restore' to continue: " answer
[[ "${answer}" == "restore" ]] || { echo "aborted"; exit 1; }

docker compose --project-directory "${COMPOSE_DIR}" stop app
gunzip -c "${FILE}" | docker compose --project-directory "${COMPOSE_DIR}" exec -T db \
  sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose --project-directory "${COMPOSE_DIR}" start app
echo "restore complete"
