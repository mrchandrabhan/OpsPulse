#!/usr/bin/env bash
# Nightly PostgreSQL backup with compression, integrity check, retention and optional S3 offsite copy.
# Cron:  15 2 * * *  /opt/opspulse/scripts/backup_postgres.sh >> /var/log/opspulse-backup.log 2>&1
set -Eeuo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/opspulse}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
COMPOSE_DIR="${COMPOSE_DIR:-/opt/opspulse}"
S3_BUCKET="${S3_BUCKET:-}"          # e.g. s3://my-opspulse-backups (optional)
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="${BACKUP_DIR}/opspulse_${STAMP}.sql.gz"

log() { printf '%s [backup] %s\n' "$(date -u +%FT%TZ)" "$*"; }
trap 'log "FAILED at line ${LINENO}"; rm -f "${FILE}"; exit 1' ERR

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

log "dumping database to ${FILE}"
docker compose --project-directory "${COMPOSE_DIR}" exec -T db \
  sh -c 'pg_dump --clean --if-exists -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip -9 > "${FILE}"

gzip -t "${FILE}"                                    # verify archive integrity
sha256sum "${FILE}" > "${FILE}.sha256"
log "backup ok ($(du -h "${FILE}" | cut -f1))"

if [[ -n "${S3_BUCKET}" ]]; then
  aws s3 cp "${FILE}" "${S3_BUCKET}/" --storage-class STANDARD_IA --only-show-errors
  aws s3 cp "${FILE}.sha256" "${S3_BUCKET}/" --only-show-errors
  log "offsite copy uploaded to ${S3_BUCKET}"
fi

deleted=$(find "${BACKUP_DIR}" -name 'opspulse_*.sql.gz*' -mtime "+${RETENTION_DAYS}" -print -delete | wc -l)
log "retention: removed ${deleted} file(s) older than ${RETENTION_DAYS} days"
