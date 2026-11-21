#!/usr/bin/env bash
# EvalixAI database backup — compressed mongodump with retention and an
# optional off-site copy. Run daily from cron, e.g.:
#   15 2 * * *  cd /srv/evalix && ./scripts/backup.sh >> /var/log/evalix-backup.log 2>&1
#
# Env:
#   MONGODB_URL           (required) e.g. mongodb://127.0.0.1:27018
#   MONGODB_DB_NAME       database to dump (default: evalixai)
#   BACKUP_DIR            where archives are written (default: ./backups)
#   BACKUP_KEEP_DAYS      local retention in days (default: 14)
#   BACKUP_S3_URI         optional, e.g. s3://my-bucket/evalix — uploaded with the aws CLI
#
# Restore (overwrites the target database — test on a copy first!):
#   mongorestore --uri="$MONGODB_URL" --gzip --archive=backups/evalix-<stamp>.archive.gz --drop
#
# Uploaded files (resumes, photos, evidence) live in object storage: enable
# versioning / replication on that bucket — this script covers the database.
set -euo pipefail

if [[ -f .env ]]; then
  # Pick up MONGODB_URL etc. without exporting everything else in .env.
  eval "$(grep -E '^(MONGODB_URL|MONGODB_DB_NAME|BACKUP_[A-Z_]+)=' .env | sed 's/^/export /')"
fi

: "${MONGODB_URL:?MONGODB_URL is required}"
DB="${MONGODB_DB_NAME:-evalixai}"
DIR="${BACKUP_DIR:-./backups}"
KEEP="${BACKUP_KEEP_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="$DIR/evalix-$STAMP.archive.gz"

mkdir -p "$DIR"
chmod 700 "$DIR"

echo "[$(date -u +%FT%TZ)] dumping database '$DB'…"
mongodump --uri="$MONGODB_URL" --db="$DB" --gzip --archive="$FILE" --quiet
chmod 600 "$FILE"

# Fail loudly if the archive is empty or unreadable.
if [[ ! -s "$FILE" ]]; then
  echo "backup FAILED: $FILE is empty" >&2
  exit 1
fi
mongorestore --uri="$MONGODB_URL" --gzip --archive="$FILE" --dryRun --quiet  # reads the archive, writes nothing

echo "[$(date -u +%FT%TZ)] wrote $FILE ($(du -h "$FILE" | cut -f1))"

if [[ -n "${BACKUP_S3_URI:-}" ]]; then
  aws s3 cp "$FILE" "${BACKUP_S3_URI%/}/" --only-show-errors --sse AES256
  echo "[$(date -u +%FT%TZ)] uploaded to $BACKUP_S3_URI"
fi

find "$DIR" -name 'evalix-*.archive.gz' -type f -mtime "+$KEEP" -print -delete
echo "[$(date -u +%FT%TZ)] done"
