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

# Decrypt the whole backup before pg_restore sees any of it: a pipeline would feed
# pg_restore partial plaintext before age has finished authenticating the file.
plain_tmp=""
cleanup() {
  if [[ -n "$plain_tmp" ]]; then
    rm -f -- "$plain_tmp"
  fi
}
trap cleanup EXIT
# Turn signals into an exit so the EXIT trap removes the plaintext.
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

plain_tmp="$(mktemp "${TMPDIR:-/tmp}/portal-restore.XXXXXX")"
chmod 600 "$plain_tmp"

echo "Decrypting backup..."
if ! age --decrypt --identity "$AGE_IDENTITY_FILE" "$BACKUP_FILE" > "$plain_tmp"; then
  echo "Decryption failed; target database was not changed." >&2
  exit 1
fi

echo "Restoring into the explicitly supplied target database..."
# The dump is passed on stdin so containerized pg_restore wrappers need no access to TMPDIR.
pg_restore --clean --if-exists --single-transaction --exit-on-error --no-owner --no-acl \
  --dbname="$RESTORE_DATABASE_URL" < "$plain_tmp"

echo "Restore command completed. Run the application-level verification checklist before switching traffic."
