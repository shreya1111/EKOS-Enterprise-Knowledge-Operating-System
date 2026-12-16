#!/usr/bin/env bash
# =============================================================================
# EKOS - PostgreSQL restore (Phase 6)
#
# Usage:
#   ./infrastructure/backup/restore-postgres.sh --file <dump>
#   ./infrastructure/backup/restore-postgres.sh --latest
#   ./infrastructure/backup/restore-postgres.sh --latest --dry-run
#   ./infrastructure/backup/restore-postgres.sh --file <dump> --target ekos_restore_test
#
# THIS IS A DESTRUCTIVE OPERATION. Restoring over the live database discards every
# write made since the dump was taken. It requires typed confirmation unless
# --force is given (which exists so rollback.sh can call it non-interactively).
#
# Two things this script does that a bare `pg_restore` does not:
#
#   1. It takes a SAFETY DUMP of the current database first. If the restore turns
#      out to be the wrong backup, or the dump is corrupt, that is the only way
#      back - and it is exactly the moment you would not have thought to take one.
#
#   2. It stops the application containers before restoring. Restoring underneath
#      a live application interleaves restored rows with newly written ones and
#      produces a state that matches neither the backup nor the previous live
#      data.
#
# --target restores into a DIFFERENT database instead, leaving production
# untouched. That is the right way to verify a backup is restorable, and the
# recommended mode for routine DR drills.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

DUMP_FILE=""
USE_LATEST=false
FORCE=false
DRY_RUN=false
TARGET_DB=""
SKIP_SAFETY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      DUMP_FILE="${2:?}"
      shift 2
      ;;
    --latest)
      USE_LATEST=true
      shift
      ;;
    --target)
      TARGET_DB="${2:?}"
      shift 2
      ;;
    --force)
      FORCE=true
      shift
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --no-safety-dump)
      SKIP_SAFETY=true
      shift
      ;;
    -h | --help)
      sed -n '2,30p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

DB_USER="${POSTGRES_USER:-ekos}"
LIVE_DB="${POSTGRES_DB:-ekos}"
RESTORE_DB="${TARGET_DB:-$LIVE_DB}"
IS_TEST_RESTORE=false
[[ "$RESTORE_DB" != "$LIVE_DB" ]] && IS_TEST_RESTORE=true

# ---------------------------------------------------------------------------
# Locate the dump
# ---------------------------------------------------------------------------
if [[ "$USE_LATEST" == true ]]; then
  DUMP_FILE="$(find "$BACKUP_ROOT" -name 'postgres-*.dump*' ! -name '*.sha256' ! -name '*.log' -type f \
    -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n1 | cut -d' ' -f2- || true)"
  [[ -n "$DUMP_FILE" ]] || bdie "no PostgreSQL dump found under ${BACKUP_ROOT}"
  blog "latest dump: ${DUMP_FILE}"
fi

[[ -n "$DUMP_FILE" ]] || bdie "specify --file <dump> or --latest"
[[ -f "$DUMP_FILE" ]] || bdie "file not found: ${DUMP_FILE}"

require_service postgres

# ---------------------------------------------------------------------------
# Decrypt / decompress into a temp file when needed.
#
# pg_restore needs a seekable custom-format archive, so an encrypted or gzipped
# artefact has to be materialised first.
# ---------------------------------------------------------------------------
WORK_DIR="$(mktemp -d)"
cleanup() { rm -rf "$WORK_DIR"; }
trap cleanup EXIT

RESTORE_SOURCE="$DUMP_FILE"

case "$DUMP_FILE" in
  *.age)
    command -v age >/dev/null || bdie "the backup is age-encrypted but 'age' is not installed"
    blog "decrypting with age (identity file: ${AGE_IDENTITY_FILE:-~/.age/key.txt})"
    age -d -i "${AGE_IDENTITY_FILE:-$HOME/.age/key.txt}" -o "${WORK_DIR}/restore.dump" "$DUMP_FILE" ||
      bdie "decryption failed"
    RESTORE_SOURCE="${WORK_DIR}/restore.dump"
    ;;
  *.gpg)
    command -v gpg >/dev/null || bdie "the backup is gpg-encrypted but 'gpg' is not installed"
    blog "decrypting with gpg"
    gpg --batch --yes -o "${WORK_DIR}/restore.dump" -d "$DUMP_FILE" || bdie "decryption failed"
    RESTORE_SOURCE="${WORK_DIR}/restore.dump"
    ;;
esac

if [[ "$RESTORE_SOURCE" == *.gz ]]; then
  blog "decompressing"
  gunzip -c "$RESTORE_SOURCE" >"${WORK_DIR}/restore.dump"
  RESTORE_SOURCE="${WORK_DIR}/restore.dump"
fi

# ---------------------------------------------------------------------------
# Verify the archive BEFORE touching the database
# ---------------------------------------------------------------------------
if [[ -f "${DUMP_FILE}.sha256" ]]; then
  blog "verifying checksum"
  verify_checksum "$DUMP_FILE" && bok "checksum ok" || bdie "CHECKSUM MISMATCH - the file is corrupt, refusing to restore"
fi

blog "inspecting the archive"
TOC="$(bcompose exec -T postgres pg_restore --list /dev/stdin <"$RESTORE_SOURCE" 2>/dev/null || true)"
[[ -n "$TOC" ]] || bdie "pg_restore cannot read this archive - it is not a valid custom-format dump"

OBJECT_COUNT="$(echo "$TOC" | grep -c '^[0-9]' || echo 0)"
TABLE_COUNT="$(echo "$TOC" | grep -c 'TABLE DATA' || echo 0)"
AI_TABLES="$(echo "$TOC" | grep -c 'TABLE DATA public ai_' || echo 0)"
blog "archive contains ${OBJECT_COUNT} objects, ${TABLE_COUNT} tables with data, ${AI_TABLES} ai_* tables"

if [[ "${AI_TABLES:-0}" -lt 1 ]]; then
  bwarn "this dump has no ai_* table data - restoring it would leave Phase 3/4 state empty"
fi

if [[ "$DRY_RUN" == true ]]; then
  printf '\n%s\n' "$TOC" | head -n 40
  bok "dry run: the archive is valid and restorable. Nothing was changed."
  exit 0
fi

# ---------------------------------------------------------------------------
# Confirmation
# ---------------------------------------------------------------------------
if [[ "$IS_TEST_RESTORE" == true ]]; then
  blog "test restore into database '${RESTORE_DB}' - the live database '${LIVE_DB}' is untouched"
elif [[ "$FORCE" != true ]]; then
  printf "\n${_RED}================ DESTRUCTIVE OPERATION ================${_NC}\n"
  printf "  restoring: %s\n" "$DUMP_FILE"
  printf "  into:      %s (LIVE DATABASE)\n" "$LIVE_DB"
  printf "\n${_RED}Every write made since this backup was taken will be PERMANENTLY LOST.${_NC}\n"
  printf "\nType 'RESTORE %s' to proceed: " "$LIVE_DB"
  read -r answer
  [[ "$answer" == "RESTORE ${LIVE_DB}" ]] || bdie "aborted"
fi

# ---------------------------------------------------------------------------
# Stop writers
# ---------------------------------------------------------------------------
STOPPED=false
if [[ "$IS_TEST_RESTORE" == false ]]; then
  blog "stopping application containers"
  bcompose stop api api-worker ai ai-worker >/dev/null 2>&1 || true
  STOPPED=true
fi

restart_apps() {
  if [[ "$STOPPED" == true ]]; then
    blog "restarting application containers"
    bcompose up -d ai ai-worker api api-worker >/dev/null 2>&1 || bwarn "failed to restart services - CHECK MANUALLY"
    STOPPED=false
  fi
}
trap 'restart_apps; cleanup' EXIT

# ---------------------------------------------------------------------------
# Safety dump of the current state
# ---------------------------------------------------------------------------
if [[ "$IS_TEST_RESTORE" == false && "$SKIP_SAFETY" == false ]]; then
  SAFETY_DIR="${BACKUP_ROOT}/pre-restore"
  mkdir -p "$SAFETY_DIR"
  chmod 700 "$SAFETY_DIR"
  SAFETY_FILE="${SAFETY_DIR}/pre-restore-${LIVE_DB}-${TIMESTAMP}.dump"
  blog "taking a safety dump of the CURRENT database first"
  if bcompose exec -T postgres pg_dump -U "$DB_USER" -d "$LIVE_DB" \
    --format=custom --compress=6 --no-owner --no-privileges >"$SAFETY_FILE" 2>/dev/null &&
    [[ "$(file_size "$SAFETY_FILE")" -gt 1024 ]]; then
    write_checksum "$SAFETY_FILE"
    bok "safety dump: ${SAFETY_FILE} ($(human_size "$(file_size "$SAFETY_FILE")"))"
  else
    rm -f "$SAFETY_FILE"
    bwarn "safety dump failed"
    if [[ "$FORCE" != true ]]; then
      bdie "refusing to restore without a safety dump (override with --no-safety-dump)"
    fi
  fi
fi

# ---------------------------------------------------------------------------
# Restore
# ---------------------------------------------------------------------------
if [[ "$IS_TEST_RESTORE" == true ]]; then
  blog "creating target database '${RESTORE_DB}'"
  bcompose exec -T postgres psql -U "$DB_USER" -d postgres -c "DROP DATABASE IF EXISTS \"${RESTORE_DB}\"" >/dev/null
  bcompose exec -T postgres psql -U "$DB_USER" -d postgres -c "CREATE DATABASE \"${RESTORE_DB}\"" >/dev/null
fi

blog "restoring into '${RESTORE_DB}'"

# --clean --if-exists drops existing objects first, so the result matches the dump
# exactly rather than being a merge of old and new schema.
#
# --single-transaction is deliberately NOT used together with --clean: a DROP of a
# non-existent object inside a single transaction aborts the whole restore. The
# error count is checked afterwards instead.
RESTORE_LOG="${WORK_DIR}/restore.log"
set +e
bcompose exec -T postgres pg_restore \
  -U "$DB_USER" \
  -d "$RESTORE_DB" \
  --clean --if-exists \
  --no-owner --no-privileges \
  --exit-on-error=false \
  --verbose \
  /dev/stdin <"$RESTORE_SOURCE" >"$RESTORE_LOG" 2>&1
RESTORE_RC=$?
set -e

ERROR_COUNT="$(grep -ci 'error:' "$RESTORE_LOG" 2>/dev/null || echo 0)"

if [[ "$RESTORE_RC" -ne 0 && "${ERROR_COUNT:-0}" -gt 0 ]]; then
  bwarn "pg_restore reported ${ERROR_COUNT} error(s):"
  grep -i 'error:' "$RESTORE_LOG" | head -n 20 >&2
  # Some errors are expected and harmless (dropping objects that do not exist on
  # a fresh database), so this is a warning rather than an abort. The verification
  # below is the real gate.
  bwarn "continuing to verification - some DROP errors are normal on a clean target"
fi

# ---------------------------------------------------------------------------
# Verify
# ---------------------------------------------------------------------------
blog "verifying the restored database"

q() { bcompose exec -T postgres psql -U "$DB_USER" -d "$RESTORE_DB" -tAc "$1" 2>/dev/null | tr -d '[:space:]'; }

TABLES="$(q "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'")"
AI_RESTORED="$(q "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name LIKE 'ai_%'")"
USERS="$(q "SELECT count(*) FROM users")"
PRISMA="$(q "SELECT count(*) FROM _prisma_migrations WHERE finished_at IS NOT NULL")"
ALEMBIC="$(q "SELECT version_num FROM alembic_version LIMIT 1")"

printf "\n  tables:              %s\n" "${TABLES:-?}"
printf "  ai_* tables:         %s\n" "${AI_RESTORED:-?}"
printf "  users:               %s\n" "${USERS:-?}"
printf "  prisma migrations:   %s\n" "${PRISMA:-?}"
printf "  alembic revision:    %s\n" "${ALEMBIC:-none}"

FAILURES=0
[[ "${TABLES:-0}" -ge 20 ]] || {
  bwarn "expected at least 20 tables"
  FAILURES=$((FAILURES + 1))
}
[[ "${AI_RESTORED:-0}" -ge 13 ]] || {
  bwarn "expected at least 13 ai_* tables (Phase 3/4)"
  FAILURES=$((FAILURES + 1))
}
[[ "${PRISMA:-0}" -ge 1 ]] || {
  bwarn "no applied Prisma migrations recorded"
  FAILURES=$((FAILURES + 1))
}

# ANALYZE after a restore: the planner has no statistics for freshly loaded
# tables, so the first queries would use bad plans and look pathologically slow.
blog "running ANALYZE to rebuild planner statistics"
bcompose exec -T postgres psql -U "$DB_USER" -d "$RESTORE_DB" -c 'ANALYZE' >/dev/null 2>&1 || bwarn "ANALYZE failed"

restart_apps
trap cleanup EXIT

if [[ "$FAILURES" -gt 0 ]]; then
  printf "\n${_YELLOW}Restore completed with %d verification warning(s). Review the output above.${_NC}\n" "$FAILURES"
  exit 2
fi

printf "\n${_GREEN}Restore completed and verified: %s${_NC}\n" "$RESTORE_DB"
if [[ "$IS_TEST_RESTORE" == true ]]; then
  printf "Drop the test database when finished:\n"
  printf "  docker compose -f %s exec postgres psql -U %s -d postgres -c 'DROP DATABASE \"%s\"'\n" \
    "$BACKUP_COMPOSE_FILE" "$DB_USER" "$RESTORE_DB"
fi
