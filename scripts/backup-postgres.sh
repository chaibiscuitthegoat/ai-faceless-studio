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
trap 'rm -f "$temporary_file"' EXIT
umask 077

docker compose exec -T db sh -ec '
  exec pg_dump -Fc -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"
' > "$temporary_file"

if [[ ! -s "$temporary_file" ]]; then
  echo "Backup failed: dump file is empty." >&2
  exit 1
fi
mv "$temporary_file" "$backup_file"
(
  cd "$backup_dir"
  sha256sum "$(basename "$backup_file")" > "$(basename "$backup_file").sha256"
)
echo "Database backup created: $backup_file"
echo "Checksum: $backup_file.sha256"
