#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  echo "Usage: $0 <backup.dump> --confirm --confirm-target-db <database-name>" >&2
  echo "This replaces objects in the explicitly named configured PostgreSQL database." >&2
}
if [[ $# -ne 4 || "$2" != "--confirm" || "$3" != "--confirm-target-db" || -z "$4" ]]; then
  usage
  exit 2
fi
backup_file="$1"
confirmed_database="$4"
if [[ ! -f "$backup_file" || ! -s "$backup_file" ]]; then
  echo "Backup file does not exist or is empty: $backup_file" >&2
  exit 1
fi
if [[ ! -f "$backup_file.sha256" ]]; then
  echo "Expected checksum file not found: $backup_file.sha256" >&2
  exit 1
fi
(cd "$(dirname "$backup_file")" && sha256sum --check "$(basename "$backup_file").sha256")

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required." >&2
  exit 1
fi
running_services="$(docker compose ps --status running --services)"
if ! grep -qx db <<<"$running_services"; then
  echo "The Compose db service must be running." >&2
  exit 1
fi
for service in api worker; do
  if grep -qx "$service" <<<"$running_services"; then
    echo "Refusing restore: stop the $service service first with docker compose stop api worker." >&2
    exit 1
  fi
done

configured_database="$(docker compose exec -T db sh -ec 'printf "%s" "$POSTGRES_DB"')"
if [[ "$configured_database" != "$confirmed_database" ]]; then
  echo "Refusing restore: confirmed database name does not match configured database." >&2
  exit 1
fi

# Validate the archive before any destructive restore operation.
docker compose exec -T db pg_restore --list < "$backup_file" >/dev/null
echo "Validated backup archive and target database: $configured_database"
echo "Restoring $backup_file into the confirmed database."
docker compose exec -T db sh -ec '
  exec pg_restore --clean --if-exists --no-owner --no-privileges \
    -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"
' < "$backup_file"
echo "Restore command completed. Verify application health, records and media references before reopening traffic."
