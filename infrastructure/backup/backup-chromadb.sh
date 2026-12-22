#!/usr/bin/env bash
# =============================================================================
# EKOS - ChromaDB / AI storage backup (Phase 6)
#
# Usage:
#   ./infrastructure/backup/backup-chromadb.sh
#   ./infrastructure/backup/backup-chromadb.sh --dir /path --tag predeploy-abc123
#   ./infrastructure/backup/backup-chromadb.sh --quiesce   # pause writers first
#
# WHAT THIS BACKS UP
#
# ChromaDB runs EMBEDDED (persistent mode) in this deployment - there is no server
# process, just SQLite plus HNSW index files on the `ai_storage` volume. The same
# volume also holds uploaded documents, the BM25 index cache and the embedding
# cache, so all of it is archived together:
#
#   storage/chromadb/        vector store (SQLite + HNSW segments)
#   storage/documents/       original uploaded files
#   storage/bm25_cache/      lexical index (rebuildable, but slow)
#   storage/embedding_cache/ cached embeddings (rebuildable, costs API calls)
#
# CONSISTENCY CAVEAT
#
# Archiving a live SQLite file can capture a torn write, and the HNSW segment
# files must match the SQLite metadata or the collection fails to load. Chroma has
# no "flush and freeze" API, so:
#
#   --quiesce  stops ai + ai-worker for the duration of the copy. Slower and
#              involves brief downtime, but the archive is guaranteed loadable.
#   default    copies live. Fine for the common case (writes only occur during
#              ingestion) and the risk is bounded: vectors can be regenerated from
#              the documents in Postgres, they are derived data.
#
# Use --quiesce for the nightly scheduled backup, live copies for ad-hoc ones.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

TARGET_DIR=""
LABEL="$TIMESTAMP"
QUIESCE=false
SKIP_CACHES=false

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
    --quiesce)
      QUIESCE=true
      shift
      ;;
    # Caches are fully rebuildable; excluding them can cut the archive size
    # substantially on a large corpus.
    --skip-caches)
      SKIP_CACHES=true
      shift
      ;;
    -h | --help)
      sed -n '2,36p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

[[ -n "$TARGET_DIR" ]] || TARGET_DIR="$(backup_dir_for "$(backup_tier)" "$LABEL")"
mkdir -p "$TARGET_DIR"
[[ -f "${TARGET_DIR}/MANIFEST.json" ]] || manifest_init "$TARGET_DIR"

STORAGE_PATH="/app/apps/ai/storage"
ARCHIVE="${TARGET_DIR}/chromadb-aistorage-${TIMESTAMP}.tar.gz"

# ---------------------------------------------------------------------------
# Read the volume through a throwaway alpine container rather than through the
# `ai` service. That way the backup works even when the AI service is stopped,
# crash-looping, or quiesced - exactly the situations in which you most want a
# backup.
# ---------------------------------------------------------------------------
volume_exec() {
  docker run --rm \
    -v ekos_ai_storage:/data:ro \
    alpine:3.20 "$@"
}

docker volume inspect ekos_ai_storage >/dev/null 2>&1 ||
  bdie "volume ekos_ai_storage does not exist - is the production stack deployed?"

# ---------------------------------------------------------------------------
# Inventory before archiving, so the manifest records what should come back.
# ---------------------------------------------------------------------------
CHROMA_SIZE="$(volume_exec du -sk /data/chromadb 2>/dev/null | awk '{print $1 * 1024}' || echo 0)"
DOCS_SIZE="$(volume_exec du -sk /data/documents 2>/dev/null | awk '{print $1 * 1024}' || echo 0)"
DOC_FILES="$(volume_exec sh -c 'find /data/documents -type f 2>/dev/null | wc -l' || echo 0)"
blog "chromadb: $(human_size "$CHROMA_SIZE"), documents: $(human_size "$DOCS_SIZE") in ${DOC_FILES// /} file(s)"

STOPPED=false
if [[ "$QUIESCE" == true ]]; then
  if bcompose ps --services --filter status=running 2>/dev/null | grep -qE '^(ai|ai-worker)$'; then
    bwarn "quiescing: stopping ai and ai-worker for a consistent copy"
    bcompose stop ai ai-worker
    STOPPED=true
  fi
fi

# Always restart what we stopped, even on failure or interrupt.
restore_services() {
  if [[ "$STOPPED" == true ]]; then
    blog "restarting ai and ai-worker"
    bcompose up -d ai ai-worker >/dev/null 2>&1 || bwarn "failed to restart ai services - CHECK MANUALLY"
    STOPPED=false
  fi
}
trap restore_services EXIT INT TERM

# ---------------------------------------------------------------------------
# Archive
# ---------------------------------------------------------------------------
TAR_EXCLUDES=(
  --exclude='./hf_cache'         # re-downloadable model weights, hundreds of MB
  --exclude='./.health_probe'    # written by the readiness probe
  --exclude='./*.tmp'
  --exclude='./*.lock'
)
if [[ "$SKIP_CACHES" == true ]]; then
  TAR_EXCLUDES+=(--exclude='./bm25_cache' --exclude='./embedding_cache')
  blog "excluding rebuildable caches (--skip-caches)"
fi

blog "archiving ${STORAGE_PATH}"
if docker run --rm \
  -v ekos_ai_storage:/data:ro \
  alpine:3.20 tar -czf - -C /data "${TAR_EXCLUDES[@]}" . >"$ARCHIVE" 2>/dev/null; then
  bok "archive written: $(human_size "$(file_size "$ARCHIVE")")"
else
  rm -f "$ARCHIVE"
  bdie "ChromaDB/AI storage backup FAILED"
fi

restore_services
trap - EXIT INT TERM

# ---------------------------------------------------------------------------
# Verify the archive is readable and contains what it should. `tar -tzf` walks the
# whole archive, which detects truncation and gzip corruption.
# ---------------------------------------------------------------------------
blog "verifying archive integrity"
ENTRIES="$(tar -tzf "$ARCHIVE" 2>/dev/null | wc -l | tr -d ' ')"
[[ "${ENTRIES:-0}" -gt 0 ]] || bdie "archive is unreadable or empty"

if tar -tzf "$ARCHIVE" 2>/dev/null | grep -q 'chromadb/chroma.sqlite3'; then
  bok "archive verified: ${ENTRIES} entries, chroma.sqlite3 present"
else
  bwarn "archive has ${ENTRIES} entries but no chromadb/chroma.sqlite3 - the vector store may be empty (no documents ingested yet)"
fi

write_checksum "$ARCHIVE"
FINAL="$(maybe_encrypt "$ARCHIVE")"
[[ "$FINAL" == "$ARCHIVE" ]] || write_checksum "$FINAL"

manifest_add "$TARGET_DIR" "chromadb" "$FINAL" "ok" \
  "quiesced=${QUIESCE}; entries=${ENTRIES}; chromadb=$(human_size "$CHROMA_SIZE"); documents=$(human_size "$DOCS_SIZE")"

bok "ChromaDB / AI storage backup complete -> ${TARGET_DIR}"
