#!/usr/bin/env bash
set -Eeuo pipefail

# Run from the repository root. The dump is streamed from the DB container
# so database credentials never need to be passed on the host command line.
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required." >&2
  exit 1
fi
if ! docker compose ps --status running --services | grep -qx db; then
  echo "The Compose db service must be running. Start it with: docker compose up -d db" >&2
  exit 1
fi

backup_dir="${BACKUP_DIR:-backups}"
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_file="$backup_dir/ai-faceless-studio-$timestamp.dump"
temporary_file="$backup_file.tmp"
checksum_file="$backup_file.sha256"
temporary_checksum="$checksum_file.tmp"
trap 'rm -f "$temporary_file" "$temporary_checksum"' EXIT
umask 077

docker compose exec -T db sh -ec '
  exec pg_dump -Fc -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"
' > "$temporary_file"

if [[ ! -s "$temporary_file" ]]; then
  echo "Backup failed: dump file is empty." >&2
  exit 1
fi

# Validate that PostgreSQL can read the archive before publishing it.
docker compose exec -T db pg_restore --list < "$temporary_file" >/dev/null

(
  cd "$backup_dir"
  checksum="$(sha256sum < "$(basename "$temporary_file")")"
  printf '%s  %s\n' "${checksum%% *}" "$(basename "$backup_file")" > "$(basename "$temporary_checksum")"
  mv "$(basename "$temporary_file")" "$(basename "$backup_file")"
  mv "$(basename "$temporary_checksum")" "$(basename "$checksum_file")"
)
echo "Database backup created and archive-validated: $backup_file"
echo "Checksum: $checksum_file"
