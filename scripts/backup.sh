#!/usr/bin/env bash
# Snapshots the named Docker volumes used by this stack into timestamped
# tarballs. Meant to run from cron; keeps the last $RETENTION_DAYS backups.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
VOLUMES=(arr-stack_prometheus_data arr-stack_loki_data traefik_acme)
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"

mkdir -p "$BACKUP_DIR"

for volume in "${VOLUMES[@]}"; do
  if ! docker volume inspect "$volume" >/dev/null 2>&1; then
    echo "skip: volume $volume not found"
    continue
  fi

  archive="$BACKUP_DIR/${volume}_${TIMESTAMP}.tar.gz"
  echo "==> backing up $volume -> $archive"
  docker run --rm \
    -v "${volume}:/source:ro" \
    -v "$(pwd)/$BACKUP_DIR:/backup" \
    alpine \
    tar czf "/backup/$(basename "$archive")" -C /source .
done

echo "==> pruning backups older than ${RETENTION_DAYS} days"
find "$BACKUP_DIR" -name '*.tar.gz' -mtime +"$RETENTION_DAYS" -delete
