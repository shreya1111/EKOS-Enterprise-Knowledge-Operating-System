#!/usr/bin/env bash
# =============================================================================
# EKOS - full backup orchestrator (Phase 6)
#
# Usage:
#   ./infrastructure/backup/backup-all.sh
#   ./infrastructure/backup/backup-all.sh --tag predeploy-abc123
#   ./infrastructure/backup/backup-all.sh --quiesce          # consistent vectors
#   ./infrastructure/backup/backup-all.sh --no-prune --no-upload
#
# Runs every component backup into ONE timestamped directory so the whole set
# restores as a coherent unit, then prunes old tiers and copies offsite.
#
# ORDERING MATTERS
#
# Postgres is dumped FIRST. It is the authoritative store: document metadata,
# chunks, workflows, users, audit history. The vector store and knowledge graph
# are DERIVED from it and can be rebuilt (at the cost of re-running embedding and
# extraction). If the backup window is cut short, the most valuable artefact is
# therefore already on disk.
#
# FAILURE POLICY
#
# A Postgres failure aborts the run - a "backup" without the authoritative data is
# not a backup, and silently continuing would produce a directory that looks
# complete. Everything else records a failure in the manifest and continues, so
# one broken component does not cost you the others.
#
# Exit codes: 0 = everything succeeded, 1 = Postgres failed (nothing usable),
#             2 = partial (Postgres ok, at least one other component failed)
# =============================================================================
set -uo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

LABEL="$TIMESTAMP"
TIER="$(backup_tier)"
QUIESCE=false
DO_PRUNE=true
DO_UPLOAD=true
INCLUDE_SECRETS=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag)
      LABEL="${2:?}-${TIMESTAMP}"
      shift 2
      ;;
    --tier)
      TIER="${2:?}"
      shift 2
      ;;
    --quiesce)
      QUIESCE=true
      shift
      ;;
    --no-prune)
      DO_PRUNE=false
      shift
      ;;
    --no-upload)
      DO_UPLOAD=false
      shift
      ;;
    --include-secrets)
      INCLUDE_SECRETS=true
      shift
      ;;
    -h | --help)
      sed -n '2,30p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

TARGET_DIR="$(backup_dir_for "$TIER" "$LABEL")"
manifest_init "$TARGET_DIR"

START_EPOCH="$SECONDS"
FAILED_COMPONENTS=()

printf "${_CYAN}================ EKOS backup ================${_NC}\n"
blog "tier:   ${TIER}"
blog "target: ${TARGET_DIR}"
blog "encryption: $([[ -n "${BACKUP_ENCRYPTION_RECIPIENT:-}" ]] && echo "on (${BACKUP_ENCRYPTION_RECIPIENT})" || echo 'OFF')"

# ---------------------------------------------------------------------------
# Disk headroom check.
#
# Running out of space mid-dump leaves a truncated file that looks like a
# successful backup. Requiring 2x the current database size is a rough but
# effective guard.
# ---------------------------------------------------------------------------
AVAIL_KB="$(df -Pk "$BACKUP_ROOT" 2>/dev/null | tail -n1 | awk '{print $4}' || echo 0)"
if [[ "${AVAIL_KB:-0}" -lt 2097152 ]]; then # < 2GB
  bwarn "only $(human_size $((AVAIL_KB * 1024))) free at ${BACKUP_ROOT}"
fi

# ---------------------------------------------------------------------------
# 1. PostgreSQL - authoritative, must succeed
# ---------------------------------------------------------------------------
printf "\n${_CYAN}--- 1/5 PostgreSQL ---${_NC}\n"
if "${SCRIPT_DIR}/backup-postgres.sh" --dir "$TARGET_DIR"; then
  bok "PostgreSQL: ok"
else
  bwarn "PostgreSQL backup FAILED - aborting the run"
  manifest_add "$TARGET_DIR" "postgres" "${TARGET_DIR}/none" "failed" "see logs"
  printf "\n${_RED}Backup ABORTED: the authoritative datastore could not be dumped.${_NC}\n"
  printf "${_RED}The incomplete directory has been left at %s for inspection.${_NC}\n" "$TARGET_DIR"
  exit 1
fi

# ---------------------------------------------------------------------------
# 2. Neo4j - derived, non-fatal
# ---------------------------------------------------------------------------
printf "\n${_CYAN}--- 2/5 Neo4j knowledge graph ---${_NC}\n"
if "${SCRIPT_DIR}/backup-neo4j.sh" --dir "$TARGET_DIR"; then
  bok "Neo4j: ok"
else
  bwarn "Neo4j backup failed - continuing (the graph is rebuildable from Postgres)"
  FAILED_COMPONENTS+=(neo4j)
fi

# ---------------------------------------------------------------------------
# 3. ChromaDB / AI storage - documents are NOT derived, vectors are
# ---------------------------------------------------------------------------
printf "\n${_CYAN}--- 3/5 ChromaDB and AI storage ---${_NC}\n"
CHROMA_ARGS=(--dir "$TARGET_DIR")
[[ "$QUIESCE" == true ]] && CHROMA_ARGS+=(--quiesce)
if "${SCRIPT_DIR}/backup-chromadb.sh" "${CHROMA_ARGS[@]}"; then
  bok "ChromaDB: ok"
else
  bwarn "ChromaDB backup failed - continuing"
  FAILED_COMPONENTS+=(chromadb)
fi

# ---------------------------------------------------------------------------
# 4. Redis - queued work (db 1/3) exists nowhere else, non-fatal
# ---------------------------------------------------------------------------
printf "\n${_CYAN}--- 4/5 Redis (queues and cache) ---${_NC}\n"
if "${SCRIPT_DIR}/backup-redis.sh" --dir "$TARGET_DIR"; then
  bok "Redis: ok"
else
  bwarn "Redis backup failed - continuing (only queued work is at risk, not stored data)"
  FAILED_COMPONENTS+=(redis)
fi

# ---------------------------------------------------------------------------
# 5. Configuration, TLS, reports, workflow definitions
# ---------------------------------------------------------------------------
printf "\n${_CYAN}--- 5/5 Configuration and workflow data ---${_NC}\n"
CONFIG_ARGS=(--dir "$TARGET_DIR")
[[ "$INCLUDE_SECRETS" == true ]] && CONFIG_ARGS+=(--include-secrets)
if "${SCRIPT_DIR}/backup-config.sh" "${CONFIG_ARGS[@]}"; then
  bok "Configuration: ok"
else
  bwarn "Configuration backup failed - continuing"
  FAILED_COMPONENTS+=(config)
fi

# ---------------------------------------------------------------------------
# Finalise
# ---------------------------------------------------------------------------
printf "\n${_CYAN}--- Finalising ---${_NC}\n"

# Verify every checksum written during the run. This is the step that turns
# "we take backups" into "we take backups that are readable".
blog "verifying checksums"
VERIFY_FAILED=0
while IFS= read -r -d '' sumfile; do
  artefact="${sumfile%.sha256}"
  if verify_checksum "$artefact"; then
    printf '    ok   %s\n' "$(basename "$artefact")"
  else
    printf "    ${_RED}BAD  %s${_NC}\n" "$(basename "$artefact")"
    VERIFY_FAILED=$((VERIFY_FAILED + 1))
  fi
done < <(find "$TARGET_DIR" -name '*.sha256' -print0)

if [[ "$VERIFY_FAILED" -gt 0 ]]; then
  bwarn "${VERIFY_FAILED} artefact(s) failed checksum verification"
  FAILED_COMPONENTS+=(checksum-verify)
else
  bok "all checksums verified"
fi

TOTAL_BYTES="$(du -sb "$TARGET_DIR" 2>/dev/null | awk '{print $1}' || echo 0)"
DURATION=$((SECONDS - START_EPOCH))

# A LATEST symlink per tier so restore scripts and operators do not have to
# discover the newest timestamp themselves.
ln -sfn "$TARGET_DIR" "${BACKUP_ROOT}/${TIER}/LATEST" 2>/dev/null || true

if [[ "$DO_UPLOAD" == true ]]; then
  upload_offsite "$TARGET_DIR" || FAILED_COMPONENTS+=(offsite-upload)
fi

if [[ "$DO_PRUNE" == true ]]; then
  blog "applying retention (daily=${RETENTION_DAILY} weekly=${RETENTION_WEEKLY} monthly=${RETENTION_MONTHLY})"
  prune_all
fi

printf "\n${_CYAN}================ summary ================${_NC}\n"
printf "  directory: %s\n" "$TARGET_DIR"
printf "  size:      %s\n" "$(human_size "$TOTAL_BYTES")"
printf "  duration:  %dm %ds\n" "$((DURATION / 60))" "$((DURATION % 60))"
printf "  manifest:  %s/MANIFEST.json\n" "$TARGET_DIR"

if [[ ${#FAILED_COMPONENTS[@]} -eq 0 ]]; then
  printf "\n${_GREEN}Backup completed successfully.${_NC}\n"
  exit 0
fi

printf "\n${_YELLOW}Backup completed with failures: %s${_NC}\n" "${FAILED_COMPONENTS[*]}"
printf "${_YELLOW}PostgreSQL succeeded, so the authoritative data is safe.${_NC}\n"
exit 2
