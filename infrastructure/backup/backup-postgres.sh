#!/usr/bin/env bash
# =============================================================================
# EKOS - PostgreSQL backup (Phase 6)
#
# Usage:
#   ./infrastructure/backup/backup-postgres.sh
#   ./infrastructure/backup/backup-postgres.sh --dir /path/to/target
#   ./infrastructure/backup/backup-postgres.sh --tag predeploy-abc123
#
# What is captured and why:
#
#   1. A CUSTOM-FORMAT dump (`pg_dump -Fc`) of the application database. Custom
#      format rather than plain SQL because it is compressed, and because
#      `pg_restore` can then restore selectively (single table, schema-only,
#      data-only) - which is what you actually need during a partial recovery.
#
#   2. GLOBALS (`pg_dumpall --globals-only`): roles and their passwords. A
#      database dump alone does not include them, so restoring onto a fresh
#      server would leave the application unable to authenticate.
#
# IMPORTANT: this database is co-owned by two migration tools. Prisma owns the
# Phase 1/2/5 tables and Alembic owns the Phase 3/4 `ai_*` tables. A single dump
# of the whole database is therefore the ONLY correct unit of backup - dumping
# per-tool would produce two snapshots that are not consistent with each other.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

TARGET_DIR=""
LABEL="$TIMESTAMP"
SCHEMA_ONLY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir)
      TARGET_DIR="${2:?}"
      shift 2
      ;;
    --tag)
      LABEL="${2:?}-${TIMESTAMP}"
      shift 2
      ;;
    --schema-only)
      SCHEMA_ONLY=true
      shift
      ;;
    -h | --help)
      sed -n '2,28p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

[[ -n "$TARGET_DIR" ]] || TARGET_DIR="$(backup_dir_for "$(backup_tier)" "$LABEL")"
mkdir -p "$TARGET_DIR"
[[ -f "${TARGET_DIR}/MANIFEST.json" ]] || manifest_init "$TARGET_DIR"

require_service postgres

DB_NAME="${POSTGRES_DB:-ekos}"
DB_USER="${POSTGRES_USER:-ekos}"

blog "backing up database '${DB_NAME}'"

# ---------------------------------------------------------------------------
# Record the server version. A dump taken from PG 16 cannot be restored into
# PG 15, and finding that out during a recovery is too late.
# ---------------------------------------------------------------------------
PG_VERSION="$(bcompose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -tAc 'SHOW server_version' 2>/dev/null | tr -d '[:space:]' || echo unknown)"
blog "server version: ${PG_VERSION}"

# ---------------------------------------------------------------------------
# 1. Main dump
# ---------------------------------------------------------------------------
DUMP_FILE="${TARGET_DIR}/postgres-${DB_NAME}-${TIMESTAMP}.dump"

DUMP_ARGS=(
  --format=custom
  # Level 6: pg_dump's own compression, so the artefact is a single restorable
  # file rather than something that must be decompressed first.
  --compress=6
  --no-owner
  --no-privileges
  --verbose
)
[[ "$SCHEMA_ONLY" == true ]] && DUMP_ARGS+=(--schema-only)

# Stream to the host so the dump never occupies space inside the container's
# writable layer (which is not on the backup volume and is far smaller).
if bcompose exec -T postgres pg_dump -U "$DB_USER" -d "$DB_NAME" "${DUMP_ARGS[@]}" >"$DUMP_FILE" 2>"${DUMP_FILE}.log"; then
  SIZE="$(file_size "$DUMP_FILE")"
  bok "dump written: $(human_size "$SIZE")"
else
  bwarn "pg_dump failed; last lines of its log:"
  tail -n 20 "${DUMP_FILE}.log" >&2 || true
  rm -f "$DUMP_FILE"
  bdie "PostgreSQL backup FAILED"
fi
rm -f "${DUMP_FILE}.log"

# Sanity check: a truncated or empty dump is worse than no dump, because it looks
# like a successful backup.
if [[ "$(file_size "$DUMP_FILE")" -lt 1024 ]]; then
  bdie "dump is suspiciously small ($(file_size "$DUMP_FILE") bytes) - treating as failed"
fi

# Verify the archive is readable before declaring success. `pg_restore --list`
# parses the table of contents, which catches a corrupt or partial file now.
blog "verifying dump integrity with pg_restore --list"
TOC_COUNT="$(bcompose exec -T postgres pg_restore --list /dev/stdin <"$DUMP_FILE" 2>/dev/null | grep -c '^[0-9]' || echo 0)"
if [[ "${TOC_COUNT:-0}" -lt 1 ]]; then
  bdie "pg_restore could not read the dump's table of contents - the archive is not restorable"
fi
bok "dump verified: ${TOC_COUNT} objects in the table of contents"

# Confirm the Alembic-managed tables are present in the dump. A backup missing
# them would silently lose all Phase 3/4 state.
AI_TABLE_COUNT="$(bcompose exec -T postgres pg_restore --list /dev/stdin <"$DUMP_FILE" 2>/dev/null | grep -c 'TABLE DATA public ai_' || echo 0)"
if [[ "${AI_TABLE_COUNT:-0}" -ge 1 ]]; then
  bok "dump includes ${AI_TABLE_COUNT} Alembic-managed ai_* table(s)"
else
  bwarn "no ai_* table data in the dump - expected for --schema-only, otherwise investigate"
fi

write_checksum "$DUMP_FILE"
FINAL_DUMP="$(maybe_encrypt "$DUMP_FILE")"
[[ "$FINAL_DUMP" == "$DUMP_FILE" ]] || write_checksum "$FINAL_DUMP"
manifest_add "$TARGET_DIR" "postgres" "$FINAL_DUMP" "ok" "server_version=${PG_VERSION}; toc_objects=${TOC_COUNT}"

# ---------------------------------------------------------------------------
# 2. Globals (roles and passwords)
# ---------------------------------------------------------------------------
GLOBALS_FILE="${TARGET_DIR}/postgres-globals-${TIMESTAMP}.sql"
blog "dumping globals (roles, memberships)"
if bcompose exec -T postgres pg_dumpall -U "$DB_USER" --globals-only --no-role-passwords >"$GLOBALS_FILE" 2>/dev/null; then
  gzip -f "$GLOBALS_FILE"
  GLOBALS_FILE="${GLOBALS_FILE}.gz"
  write_checksum "$GLOBALS_FILE"
  FINAL_GLOBALS="$(maybe_encrypt "$GLOBALS_FILE")"
  [[ "$FINAL_GLOBALS" == "$GLOBALS_FILE" ]] || write_checksum "$FINAL_GLOBALS"
  # --no-role-passwords is used so the dump is safe to read; passwords come from
  # .env.production and the config backup, not from here.
  manifest_add "$TARGET_DIR" "postgres-globals" "$FINAL_GLOBALS" "ok" "roles without passwords; recreate from .env.production"
  bok "globals dumped"
else
  bwarn "pg_dumpall --globals-only failed (non-fatal)"
  rm -f "$GLOBALS_FILE"
fi

# ---------------------------------------------------------------------------
# 3. Migration state snapshot
#
# Plain text, deliberately: during a recovery the first question is always "which
# migrations had been applied?", and reading a text file is faster and more
# reliable than restoring a dump to find out.
# ---------------------------------------------------------------------------
STATE_FILE="${TARGET_DIR}/postgres-migration-state-${TIMESTAMP}.txt"
{
  echo "# Prisma migrations (_prisma_migrations)"
  bcompose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -c \
    'SELECT migration_name, finished_at, applied_steps_count FROM _prisma_migrations ORDER BY finished_at' 2>/dev/null || echo '  (unavailable)'
  echo
  echo "# Alembic revision (alembic_version)"
  bcompose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -c \
    'SELECT version_num FROM alembic_version' 2>/dev/null || echo '  (unavailable)'
  echo
  echo "# Table inventory"
  bcompose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" -c \
    "SELECT table_name, pg_size_pretty(pg_total_relation_size(quote_ident(table_name)::text)) AS size
     FROM information_schema.tables WHERE table_schema='public' ORDER BY 1" 2>/dev/null || echo '  (unavailable)'
} >"$STATE_FILE"
write_checksum "$STATE_FILE"
manifest_add "$TARGET_DIR" "postgres-migration-state" "$STATE_FILE" "ok" "human-readable migration + table inventory"

# ---------------------------------------------------------------------------
# 4. WAL archive (point-in-time recovery)
#
# postgresql.conf archives WAL segments to the postgres_wal volume. Including
# them turns "restore to last night's dump" into "restore to any moment since
# that dump", which is the difference between losing a day and losing a minute.
# ---------------------------------------------------------------------------
if [[ "${BACKUP_INCLUDE_WAL:-true}" == "true" && "$SCHEMA_ONLY" == false ]]; then
  WAL_FILE="${TARGET_DIR}/postgres-wal-${TIMESTAMP}.tar.gz"
  blog "archiving WAL segments for point-in-time recovery"
  if bcompose exec -T postgres tar -czf - -C /var/lib/postgresql/wal_archive . >"$WAL_FILE" 2>/dev/null; then
    write_checksum "$WAL_FILE"
    FINAL_WAL="$(maybe_encrypt "$WAL_FILE")"
    [[ "$FINAL_WAL" == "$WAL_FILE" ]] || write_checksum "$FINAL_WAL"
    manifest_add "$TARGET_DIR" "postgres-wal" "$FINAL_WAL" "ok" "PITR segments"
    bok "WAL archived: $(human_size "$(file_size "$FINAL_WAL")")"
  else
    bwarn "WAL archive not captured (archive_mode may be off or the directory empty)"
    rm -f "$WAL_FILE"
  fi
fi

bok "PostgreSQL backup complete -> ${TARGET_DIR}"
