#!/usr/bin/env bash
# Create a PostgreSQL custom-format dump, encrypt it with age, and verify off-site upload.
set -Eeuo pipefail
umask 077

: "${DATABASE_URL:?Set DATABASE_URL (postgresql+asyncpg://...)}"
: "${AGE_RECIPIENT:?Set AGE_RECIPIENT to the backup recipient public key}"
: "${OFFSITE_RCLONE_REMOTE:?Set OFFSITE_RCLONE_REMOTE, e.g. remote:thorchain-backups}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

for tool in pg_dump pg_restore age rclone; do
  command -v "$tool" >/dev/null 2>&1 || {
    echo "Required tool not found: $tool" >&2
    exit 127
  }
done

# SQLAlchemy's asyncpg driver suffix is not understood by libpq tools.
PG_DUMP_URL="$DATABASE_URL"
PG_DUMP_URL="${PG_DUMP_URL/+asyncpg/}"
PG_DUMP_URL="${PG_DUMP_URL/+psycopg/}"

mkdir -p "$BACKUP_DIR"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
plain_tmp="$(mktemp "$BACKUP_DIR/.portal-$stamp.dump.XXXXXX")"
encrypted_tmp="$BACKUP_DIR/.portal-$stamp.dump.age.tmp"
final_file="$BACKUP_DIR/portal-$stamp.dump.age"
verify_tmp="$(mktemp -d "$BACKUP_DIR/.verify-$stamp.XXXXXX")"

cleanup() {
  rm -f "$plain_tmp" "$encrypted_tmp"
  rm -rf "$verify_tmp"
}
trap cleanup EXIT

echo "Creating PostgreSQL custom-format dump..."
pg_dump --format=custom --no-owner --no-acl "$PG_DUMP_URL" > "$plain_tmp"
pg_restore --list "$plain_tmp" >/dev/null

echo "Encrypting backup..."
age --encrypt --recipient "$AGE_RECIPIENT" --output "$encrypted_tmp" "$plain_tmp"
chmod 600 "$encrypted_tmp"
mv "$encrypted_tmp" "$final_file"

echo "Uploading encrypted backup off-site..."
rclone mkdir "$OFFSITE_RCLONE_REMOTE"
cp "$final_file" "$verify_tmp/"
rclone copy "$verify_tmp" "$OFFSITE_RCLONE_REMOTE"
rclone check "$verify_tmp" "$OFFSITE_RCLONE_REMOTE" --one-way

# Local retention only. Remote retention/lifecycle is configured on the storage provider.
find "$BACKUP_DIR" -type f -name 'portal-*.dump.age' -mtime "+$BACKUP_RETENTION_DAYS" -delete

echo "Backup complete and remote copy verified: $final_file"
