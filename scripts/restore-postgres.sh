#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  echo "Usage: $0 <backup.dump> --confirm" >&2
  echo "This replaces objects in the configured PostgreSQL database." >&2
}
if [[ "${1:-}" == "" || "${2:-}" != "--confirm" || $# -ne 2 ]]; then
  usage
  exit 2
fi
backup_file="$1"
if [[ ! -f "$backup_file" || ! -s "$backup_file" ]]; then
  echo "Backup file does not exist or is empty: $backup_file" >&2
  exit 1
fi
if [[ ! -f "$backup_file.sha256" ]]; then
  echo "Expected checksum file not found: $backup_file.sha256" >&2
  exit 1
fi
(cd "$(dirname "$backup_file")" && sha256sum --check "$(basename "$backup_file").sha256")

if ! docker compose ps --status running --services | grep -qx db; then
  echo "The Compose db service must be running." >&2
  exit 1
fi
echo "Restoring $backup_file into the configured database."
echo "Stop API and worker services first to prevent writes during recovery."
docker compose exec -T db sh -ec '
  exec pg_restore --clean --if-exists --no-owner --no-privileges \
    -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"
' < "$backup_file"
echo "Restore command completed. Verify application health and data before reopening traffic."
