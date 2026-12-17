#!/usr/bin/env bash
# Restore an age-encrypted PostgreSQL dump. The target database is modified.
set -Eeuo pipefail
umask 077

: "${BACKUP_FILE:?Set BACKUP_FILE to the encrypted .dump.age file}"
: "${AGE_IDENTITY_FILE:?Set AGE_IDENTITY_FILE to the private identity file path}"
: "${RESTORE_DATABASE_URL:?Set RESTORE_DATABASE_URL to the target PostgreSQL database}"
: "${RESTORE_CONFIRMATION:?Set RESTORE_CONFIRMATION=RESTORE_TO_TARGET_DATABASE to proceed}"

if [[ "$RESTORE_CONFIRMATION" != "RESTORE_TO_TARGET_DATABASE" ]]; then
  echo "Restore not confirmed; target database was not changed." >&2
  exit 2
fi

for tool in age pg_restore; do
  command -v "$tool" >/dev/null 2>&1 || {
    echo "Required tool not found: $tool" >&2
    exit 127
  }
done

if [[ ! -r "$BACKUP_FILE" || ! -r "$AGE_IDENTITY_FILE" ]]; then
  echo "Backup file or age identity is not readable." >&2
  exit 2
fi

echo "Restoring into the explicitly supplied target database..."
age --decrypt --identity "$AGE_IDENTITY_FILE" "$BACKUP_FILE" |
  pg_restore --clean --if-exists --exit-on-error --no-owner --no-acl --dbname="$RESTORE_DATABASE_URL"

echo "Restore command completed. Run the application-level verification checklist before switching traffic."
