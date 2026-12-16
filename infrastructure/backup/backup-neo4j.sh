#!/usr/bin/env bash
# =============================================================================
# EKOS - Neo4j backup (Phase 6)
#
# Usage:
#   ./infrastructure/backup/backup-neo4j.sh
#   ./infrastructure/backup/backup-neo4j.sh --dir /path --tag predeploy-abc123
#   ./infrastructure/backup/backup-neo4j.sh --method cypher   # force logical export
#
# TWO METHODS, and the choice matters
#
#   `neo4j-admin database dump` produces a consistent, fast, restorable snapshot -
#   but the COMMUNITY edition cannot dump a running database (online backup is an
#   Enterprise feature). It requires stopping Neo4j, which means downtime for the
#   Phase 4 graph and agent endpoints.
#
#   An APOC-based Cypher export runs online with no downtime, but it is slower,
#   larger, and only crash-consistent rather than transactionally consistent.
#
# Default behaviour: attempt the offline dump only if
# NEO4J_ALLOW_STOP_FOR_BACKUP=true, otherwise fall back to the online Cypher
# export. Taking the graph offline is a decision for the operator, never an
# implicit side effect of running a backup script.
#
# Losing the graph is recoverable in principle - it is derived from documents
# already stored in Postgres and can be rebuilt by re-running extraction - but a
# rebuild costs a full re-run of entity/relationship extraction over the whole
# corpus, so a real backup is much cheaper.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

TARGET_DIR=""
LABEL="$TIMESTAMP"
METHOD="auto"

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
    --method)
      METHOD="${2:?}"
      shift 2
      ;;
    -h | --help)
      sed -n '2,30p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

[[ -n "$TARGET_DIR" ]] || TARGET_DIR="$(backup_dir_for "$(backup_tier)" "$LABEL")"
mkdir -p "$TARGET_DIR"
[[ -f "${TARGET_DIR}/MANIFEST.json" ]] || manifest_init "$TARGET_DIR"

DB="${NEO4J_DATABASE:-neo4j}"
NEO_USER="${NEO4J_USER:-neo4j}"
ALLOW_STOP="${NEO4J_ALLOW_STOP_FOR_BACKUP:-false}"

if ! bcompose ps --services --filter status=running 2>/dev/null | grep -qx neo4j; then
  bwarn "neo4j is not running; skipping graph backup"
  manifest_add "$TARGET_DIR" "neo4j" "${TARGET_DIR}/neo4j-skipped" "skipped" "service not running"
  exit 0
fi

# ---------------------------------------------------------------------------
# Record graph size, so a restore can be sanity-checked against it.
# ---------------------------------------------------------------------------
cypher() {
  bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" --format plain "$1" 2>/dev/null
}

NODE_COUNT="$(cypher 'MATCH (n) RETURN count(n) AS c;' | tail -n1 | tr -dc '0-9' || echo 0)"
REL_COUNT="$(cypher 'MATCH ()-[r]->() RETURN count(r) AS c;' | tail -n1 | tr -dc '0-9' || echo 0)"
blog "graph size: ${NODE_COUNT:-0} nodes, ${REL_COUNT:-0} relationships"

if [[ "$METHOD" == "auto" ]]; then
  if [[ "$ALLOW_STOP" == "true" ]]; then
    METHOD="dump"
  else
    METHOD="cypher"
    blog "NEO4J_ALLOW_STOP_FOR_BACKUP is not true - using the online Cypher export (no downtime)"
  fi
fi

# ===========================================================================
# Method A: offline neo4j-admin dump (consistent, requires downtime)
# ===========================================================================
backup_via_dump() {
  local dump_out="${TARGET_DIR}/neo4j-${DB}-${TIMESTAMP}.dump"

  bwarn "stopping neo4j for a consistent offline dump - graph/agent endpoints will return 503 until it is back"
  bcompose stop neo4j

  # `run --rm` with the same volumes: neo4j-admin needs the data directory but the
  # server must not be running, so a one-off container is the only way to reach it.
  if bcompose run --rm --no-deps --entrypoint neo4j-admin neo4j \
    database dump "$DB" --to-stdout >"$dump_out" 2>"${dump_out}.log"; then
    bok "offline dump written"
  else
    bwarn "neo4j-admin dump failed:"
    tail -n 20 "${dump_out}.log" >&2 || true
    rm -f "$dump_out" "${dump_out}.log"
    blog "restarting neo4j"
    bcompose up -d neo4j
    return 1
  fi
  rm -f "${dump_out}.log"

  blog "restarting neo4j"
  bcompose up -d neo4j

  gzip -f "$dump_out"
  dump_out="${dump_out}.gz"
  write_checksum "$dump_out"
  local final
  final="$(maybe_encrypt "$dump_out")"
  [[ "$final" == "$dump_out" ]] || write_checksum "$final"
  manifest_add "$TARGET_DIR" "neo4j" "$final" "ok" \
    "method=admin-dump (consistent); nodes=${NODE_COUNT}; rels=${REL_COUNT}"
  bok "Neo4j offline dump complete: $(human_size "$(file_size "$final")")"
}

# ===========================================================================
# Method B: online Cypher export via APOC (no downtime)
# ===========================================================================
backup_via_cypher() {
  local export_name="neo4j-export-${TIMESTAMP}.cypher"

  # apoc.export.cypher.all writes inside the container's import/ directory, which
  # is why the file is produced there first and copied out afterwards.
  blog "exporting the graph with apoc.export.cypher.all (online)"
  if ! cypher "CALL apoc.export.cypher.all('${export_name}', {format:'cypher-shell', useOptimizations:{type:'UNWIND_BATCH', unwindBatchSize:1000}});" >/dev/null; then
    bwarn "APOC export failed - is the APOC plugin loaded and apoc.export.file.enabled=true?"
    return 1
  fi

  local out="${TARGET_DIR}/${export_name}"
  # APOC writes to the configured import directory; /var/lib/neo4j/import is the
  # default in the official image.
  if ! bcompose exec -T neo4j sh -c "cat /var/lib/neo4j/import/${export_name}" >"$out" 2>/dev/null; then
    bwarn "could not read the exported file out of the container"
    rm -f "$out"
    return 1
  fi
  # Do not leave the export inside the container consuming volume space.
  bcompose exec -T neo4j sh -c "rm -f /var/lib/neo4j/import/${export_name}" >/dev/null 2>&1 || true

  [[ -s "$out" ]] || {
    bwarn "export file is empty"
    rm -f "$out"
    return 1
  }

  gzip -f "$out"
  out="${out}.gz"
  write_checksum "$out"
  local final
  final="$(maybe_encrypt "$out")"
  [[ "$final" == "$out" ]] || write_checksum "$final"
  manifest_add "$TARGET_DIR" "neo4j" "$final" "ok" \
    "method=apoc-cypher (online, crash-consistent); nodes=${NODE_COUNT}; rels=${REL_COUNT}"
  bok "Neo4j Cypher export complete: $(human_size "$(file_size "$final")")"
}

case "$METHOD" in
  dump)
    backup_via_dump || bdie "Neo4j backup FAILED"
    ;;
  cypher)
    if ! backup_via_cypher; then
      bwarn "online export failed; falling back to a raw data-directory archive"
      # Last resort. A tar of a live data directory is NOT transactionally
      # consistent and may need recovery on restore, but it is better than
      # having nothing at all.
      raw="${TARGET_DIR}/neo4j-datadir-${TIMESTAMP}.tar.gz"
      if bcompose exec -T neo4j tar -czf - -C /data . >"$raw" 2>/dev/null; then
        write_checksum "$raw"
        final="$(maybe_encrypt "$raw")"
        [[ "$final" == "$raw" ]] || write_checksum "$final"
        manifest_add "$TARGET_DIR" "neo4j" "$final" "degraded" \
          "method=raw-datadir (NOT transactionally consistent; may require recovery on restore)"
        bwarn "raw data-directory archive taken - treat it as a last-resort copy"
      else
        rm -f "$raw"
        bdie "all Neo4j backup methods FAILED"
      fi
    fi
    ;;
  *) bdie "unknown --method '${METHOD}' (expected: auto|dump|cypher)" ;;
esac
