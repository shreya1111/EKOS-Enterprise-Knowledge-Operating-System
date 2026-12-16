#!/usr/bin/env bash
# =============================================================================
# EKOS - ChromaDB / AI storage restore (Phase 6)
#
# Usage:
#   ./infrastructure/backup/restore-chromadb.sh --file <archive>
#   ./infrastructure/backup/restore-chromadb.sh --latest
#   ./infrastructure/backup/restore-chromadb.sh --latest --dry-run
#   ./infrastructure/backup/restore-chromadb.sh --latest --only documents
#
# The AI service MUST be stopped for this. ChromaDB runs embedded, so the running
# process holds open file handles on the SQLite database and the HNSW segments;
# replacing those files underneath it corrupts the collection and the process will
# keep serving from a stale, inconsistent in-memory view until it is restarted.
#
# --only lets a single subtree be restored, which matters because the volume holds
# things with very different value:
#   documents        original uploads - NOT reproducible, the most valuable part
#   chromadb         vectors - reproducible by re-embedding (costs API calls/time)
#   bm25_cache       lexical index - cheaply rebuildable
#   embedding_cache  cached embeddings - rebuildable, costs API calls
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

ARCHIVE=""
USE_LATEST=false
FORCE=false
DRY_RUN=false
ONLY=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      ARCHIVE="${2:?}"
      shift 2
      ;;
    --latest)
      USE_LATEST=true
      shift
      ;;
    --only)
      ONLY="${2:?}"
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
    -h | --help)
      sed -n '2,22p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

if [[ "$USE_LATEST" == true ]]; then
  ARCHIVE="$(find "$BACKUP_ROOT" -name 'chromadb-aistorage-*.tar.gz*' ! -name '*.sha256' -type f \
    -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n1 | cut -d' ' -f2- || true)"
  [[ -n "$ARCHIVE" ]] || bdie "no AI storage archive found under ${BACKUP_ROOT}"
fi

[[ -n "$ARCHIVE" ]] || bdie "specify --file <archive> or --latest"
[[ -f "$ARCHIVE" ]] || bdie "file not found: ${ARCHIVE}"

blog "archive: ${ARCHIVE}"

if [[ -f "${ARCHIVE}.sha256" ]]; then
  verify_checksum "$ARCHIVE" && bok "checksum ok" || bdie "CHECKSUM MISMATCH - refusing to restore"
fi

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

SOURCE="$ARCHIVE"
case "$SOURCE" in
  *.age)
    command -v age >/dev/null || bdie "'age' is required to decrypt this archive"
    age -d -i "${AGE_IDENTITY_FILE:-$HOME/.age/key.txt}" -o "${WORK_DIR}/archive.tar.gz" "$SOURCE"
    SOURCE="${WORK_DIR}/archive.tar.gz"
    ;;
  *.gpg)
    command -v gpg >/dev/null || bdie "'gpg' is required to decrypt this archive"
    gpg --batch --yes -o "${WORK_DIR}/archive.tar.gz" -d "$SOURCE"
    SOURCE="${WORK_DIR}/archive.tar.gz"
    ;;
esac

# ---------------------------------------------------------------------------
# Inspect before touching anything
# ---------------------------------------------------------------------------
blog "inspecting the archive"
LISTING="$(tar -tzf "$SOURCE" 2>/dev/null || true)"
[[ -n "$LISTING" ]] || bdie "archive is unreadable or corrupt"

ENTRIES="$(echo "$LISTING" | wc -l | tr -d ' ')"
HAS_SQLITE=false
echo "$LISTING" | grep -q 'chromadb/chroma.sqlite3' && HAS_SQLITE=true
DOC_FILES="$(echo "$LISTING" | grep -c '^\./documents/.\+[^/]$' || echo 0)"

printf "  entries:            %s\n" "$ENTRIES"
printf "  chroma.sqlite3:     %s\n" "$([[ "$HAS_SQLITE" == true ]] && echo present || echo MISSING)"
printf "  document files:     %s\n" "$DOC_FILES"

if [[ "$DRY_RUN" == true ]]; then
  echo "$LISTING" | head -n 30
  bok "dry run: the archive is readable. Nothing was changed."
  exit 0
fi

if [[ "$FORCE" != true ]]; then
  printf "\n${_YELLOW}This replaces %s on the ekos_ai_storage volume.${_NC}\n" "${ONLY:-all AI storage}"
  printf "The ai and ai-worker containers will be stopped for the duration.\n"
  printf "Continue? [y/N] "
  read -r answer
  [[ "$answer" =~ ^[Yy]$ ]] || bdie "aborted"
fi

# ---------------------------------------------------------------------------
# Stop the AI services
# ---------------------------------------------------------------------------
STOPPED=false
if bcompose ps --services --filter status=running 2>/dev/null | grep -qE '^(ai|ai-worker)$'; then
  blog "stopping ai and ai-worker"
  bcompose stop ai ai-worker >/dev/null 2>&1 || true
  STOPPED=true
fi

restart_ai() {
  if [[ "$STOPPED" == true ]]; then
    blog "restarting ai and ai-worker"
    bcompose up -d ai ai-worker >/dev/null 2>&1 || bwarn "failed to restart ai services - CHECK MANUALLY"
    STOPPED=false
  fi
}
trap 'restart_ai; rm -rf "$WORK_DIR"' EXIT

# ---------------------------------------------------------------------------
# Safety copy of the current volume
#
# Cheap insurance: if the archive turns out to be the wrong one, the current
# vectors and documents are still recoverable.
# ---------------------------------------------------------------------------
SAFETY_DIR="${BACKUP_ROOT}/pre-restore"
mkdir -p "$SAFETY_DIR"
chmod 700 "$SAFETY_DIR"
SAFETY_FILE="${SAFETY_DIR}/pre-restore-aistorage-${TIMESTAMP}.tar.gz"
blog "taking a safety copy of the current AI storage"
if docker run --rm -v ekos_ai_storage:/data:ro alpine:3.20 \
  tar -czf - -C /data --exclude='./hf_cache' . >"$SAFETY_FILE" 2>/dev/null; then
  write_checksum "$SAFETY_FILE"
  bok "safety copy: ${SAFETY_FILE} ($(human_size "$(file_size "$SAFETY_FILE")"))"
else
  rm -f "$SAFETY_FILE"
  bwarn "safety copy failed"
  [[ "$FORCE" == true ]] || bdie "refusing to continue without a safety copy (use --force to override)"
fi

# ---------------------------------------------------------------------------
# Restore
# ---------------------------------------------------------------------------
if [[ -n "$ONLY" ]]; then
  blog "restoring only './${ONLY}'"
  # Remove the target subtree first so files deleted since the backup do not
  # survive as orphans that the index no longer references.
  docker run --rm -v ekos_ai_storage:/data alpine:3.20 \
    sh -c "rm -rf /data/${ONLY}" || bwarn "could not clear /data/${ONLY}"

  docker run --rm -i -v ekos_ai_storage:/data alpine:3.20 \
    tar -xzf - -C /data "./${ONLY}" <"$SOURCE" ||
    bdie "restore of './${ONLY}' FAILED"
else
  blog "restoring the full AI storage tree"
  # hf_cache is preserved: it holds re-downloadable model weights and is excluded
  # from backups, so wiping it would force a slow re-download on next start.
  docker run --rm -v ekos_ai_storage:/data alpine:3.20 sh -c '
    for entry in /data/*; do
      case "$(basename "$entry")" in
        hf_cache) : ;;
        *) rm -rf "$entry" ;;
      esac
    done' || bwarn "could not fully clear the volume"

  docker run --rm -i -v ekos_ai_storage:/data alpine:3.20 \
    tar -xzf - -C /data <"$SOURCE" ||
    bdie "restore FAILED"
fi

# The container runs as uid 1001 (see Dockerfile.ai.prod); tar preserves the
# archive's ownership, which may not match.
blog "fixing ownership to uid/gid 1001"
docker run --rm -v ekos_ai_storage:/data alpine:3.20 chown -R 1001:1001 /data ||
  bwarn "chown failed - the AI service may not be able to write"

bok "files restored"

# ---------------------------------------------------------------------------
# Verify
# ---------------------------------------------------------------------------
blog "verifying the restored volume"
RESTORED_DOCS="$(docker run --rm -v ekos_ai_storage:/data:ro alpine:3.20 \
  sh -c 'find /data/documents -type f 2>/dev/null | wc -l' | tr -d ' ' || echo 0)"
SQLITE_SIZE="$(docker run --rm -v ekos_ai_storage:/data:ro alpine:3.20 \
  sh -c 'stat -c %s /data/chromadb/chroma.sqlite3 2>/dev/null || echo 0' | tr -d ' ')"

printf "  documents on volume: %s\n" "${RESTORED_DOCS:-0}"
printf "  chroma.sqlite3:      %s\n" "$(human_size "${SQLITE_SIZE:-0}")"

restart_ai
trap 'rm -rf "$WORK_DIR"' EXIT

# The real test is whether the service can load the collection.
blog "waiting for the AI service to report ready"
waited=0
READY=false
while [[ "$waited" -lt 240 ]]; do
  if bcompose exec -T ai curl -fsS --max-time 10 http://localhost:8000/health/ready 2>/dev/null | grep -q '"chromadb"'; then
    STATUS="$(bcompose exec -T ai curl -fsS --max-time 10 http://localhost:8000/health/ready 2>/dev/null |
      grep -o '"chromadb":{"status":"[a-z]*"' | grep -o '[a-z]*"$' | tr -d '"' || echo unknown)"
    if [[ "$STATUS" == "healthy" ]]; then
      READY=true
      break
    fi
  fi
  sleep 10
  waited=$((waited + 10))
done

if [[ "$READY" == true ]]; then
  printf "\n${_GREEN}ChromaDB / AI storage restore complete and verified.${_NC}\n"
else
  bwarn "the AI service did not report chromadb healthy within 240s"
  bwarn "Check: docker compose -f ${BACKUP_COMPOSE_FILE} logs ai --tail 100"
  bwarn "If the collection is corrupt, the vectors can be rebuilt by re-running ingestion;"
  bwarn "the documents themselves are on the volume and in Postgres."
  exit 2
fi
