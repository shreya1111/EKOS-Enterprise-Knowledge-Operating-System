#!/usr/bin/env bash
# =============================================================================
# EKOS - Neo4j restore (Phase 6)
#
# Usage:
#   ./infrastructure/backup/restore-neo4j.sh --file <artefact>
#   ./infrastructure/backup/restore-neo4j.sh --latest
#   ./infrastructure/backup/restore-neo4j.sh --latest --dry-run
#
# The restore method is inferred from the artefact, because backup-neo4j.sh can
# produce three different kinds:
#
#   *.dump.gz     -> neo4j-admin database load   (offline, replaces the database)
#   *.cypher.gz   -> cypher-shell replay          (online-capable, additive)
#   *datadir*.tar.gz -> raw volume restore        (offline, last resort)
#
# IMPORTANT: a Cypher replay is ADDITIVE. Running it against a database that
# already holds data creates duplicate nodes unless the graph is cleared first, so
# this script clears the target by default and requires --merge to skip that.
#
# The graph is derived data: it is extracted from documents that live in Postgres.
# If a restore is not possible, re-running Phase 4 extraction rebuilds it - slower
# and it costs LLM calls, but nothing is permanently lost.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

ARTEFACT=""
USE_LATEST=false
FORCE=false
DRY_RUN=false
MERGE=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      ARTEFACT="${2:?}"
      shift 2
      ;;
    --latest)
      USE_LATEST=true
      shift
      ;;
    --force)
      FORCE=true
      shift
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --merge)
      MERGE=true
      shift
      ;;
    -h | --help)
      sed -n '2,24p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

DB="${NEO4J_DATABASE:-neo4j}"
NEO_USER="${NEO4J_USER:-neo4j}"

if [[ "$USE_LATEST" == true ]]; then
  ARTEFACT="$(find "$BACKUP_ROOT" \( -name 'neo4j-*.dump.gz*' -o -name 'neo4j-export-*.cypher.gz*' -o -name 'neo4j-datadir-*.tar.gz*' \) \
    ! -name '*.sha256' -type f -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n1 | cut -d' ' -f2- || true)"
  [[ -n "$ARTEFACT" ]] || bdie "no Neo4j backup found under ${BACKUP_ROOT}"
fi

[[ -n "$ARTEFACT" ]] || bdie "specify --file <artefact> or --latest"
[[ -f "$ARTEFACT" ]] || bdie "file not found: ${ARTEFACT}"

blog "artefact: ${ARTEFACT}"

if [[ -f "${ARTEFACT}.sha256" ]]; then
  verify_checksum "$ARTEFACT" && bok "checksum ok" || bdie "CHECKSUM MISMATCH - refusing to restore"
fi

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

# Decrypt if needed.
SOURCE="$ARTEFACT"
case "$SOURCE" in
  *.age)
    command -v age >/dev/null || bdie "'age' is required to decrypt this artefact"
    age -d -i "${AGE_IDENTITY_FILE:-$HOME/.age/key.txt}" -o "${WORK_DIR}/artefact" "$SOURCE"
    SOURCE="${WORK_DIR}/artefact"
    ;;
  *.gpg)
    command -v gpg >/dev/null || bdie "'gpg' is required to decrypt this artefact"
    gpg --batch --yes -o "${WORK_DIR}/artefact" -d "$SOURCE"
    SOURCE="${WORK_DIR}/artefact"
    ;;
esac

# Determine the method from the ORIGINAL filename; decryption strips the
# distinguishing suffix.
case "$ARTEFACT" in
  *datadir*) METHOD=datadir ;;
  *.cypher.gz*) METHOD=cypher ;;
  *.dump.gz*) METHOD=dump ;;
  *) bdie "cannot infer the restore method from the filename: $(basename "$ARTEFACT")" ;;
esac
blog "method: ${METHOD}"

if [[ "$DRY_RUN" == true ]]; then
  bok "dry run: would restore with method '${METHOD}'. Nothing was changed."
  exit 0
fi

if [[ "$FORCE" != true ]]; then
  printf "\n${_YELLOW}This replaces the contents of the Neo4j database '%s'.${_NC}\n" "$DB"
  [[ "$METHOD" != "cypher" || "$MERGE" == true ]] || printf "The existing graph will be DELETED before replay.\n"
  printf "Continue? [y/N] "
  read -r answer
  [[ "$answer" =~ ^[Yy]$ ]] || bdie "aborted"
fi

# ===========================================================================
# Method: neo4j-admin load (offline)
# ===========================================================================
restore_dump() {
  gunzip -c "$SOURCE" >"${WORK_DIR}/neo4j.dump"

  bwarn "stopping neo4j (required: neo4j-admin cannot load into a running database)"
  bcompose stop neo4j

  # --overwrite-destination is what makes this a replace rather than a failure on
  # an existing database.
  if bcompose run --rm --no-deps -T --entrypoint neo4j-admin neo4j \
    database load "$DB" --from-stdin --overwrite-destination=true <"${WORK_DIR}/neo4j.dump"; then
    bok "database loaded"
  else
    bwarn "neo4j-admin load failed"
    bcompose up -d neo4j
    return 1
  fi

  bcompose up -d neo4j
}

# ===========================================================================
# Method: Cypher replay
# ===========================================================================
restore_cypher() {
  gunzip -c "$SOURCE" >"${WORK_DIR}/graph.cypher"

  blog "ensuring neo4j is running"
  bcompose up -d neo4j
  local waited=0
  until bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" 'RETURN 1;' >/dev/null 2>&1; do
    sleep 3
    waited=$((waited + 3))
    [[ "$waited" -lt 120 ]] || bdie "neo4j did not become ready within 120s"
  done

  if [[ "$MERGE" != true ]]; then
    # Batched delete: a single `MATCH (n) DETACH DELETE n` on a large graph builds
    # one enormous transaction and exhausts the heap.
    blog "clearing the existing graph in batches"
    bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" \
      'CALL apoc.periodic.iterate("MATCH (n) RETURN n", "DETACH DELETE n", {batchSize:5000, parallel:false});' >/dev/null 2>&1 ||
      bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" \
        'MATCH (n) DETACH DELETE n;' >/dev/null
    bok "graph cleared"
  else
    bwarn "--merge: replaying on top of the existing graph (duplicates are possible)"
  fi

  blog "replaying the Cypher export (this can take a while on a large graph)"
  if bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" \
    --fail-at-end <"${WORK_DIR}/graph.cypher" >"${WORK_DIR}/replay.log" 2>&1; then
    bok "replay complete"
  else
    bwarn "replay reported errors:"
    tail -n 20 "${WORK_DIR}/replay.log" >&2 || true
    return 1
  fi
}

# ===========================================================================
# Method: raw data directory (last resort)
# ===========================================================================
restore_datadir() {
  bwarn "raw data-directory restore: the archive was NOT transactionally consistent,"
  bwarn "so Neo4j may need to run recovery on startup and some transactions may be lost."

  bcompose stop neo4j

  # Wipe first: unpacking over an existing store leaves a mix of old and new
  # segment files, which Neo4j cannot open.
  docker run --rm -v ekos_neo4j_data:/data alpine:3.20 sh -c 'rm -rf /data/* /data/.[!.]* 2>/dev/null || true'

  if docker run --rm -i -v ekos_neo4j_data:/data alpine:3.20 \
    tar -xzf - -C /data <"$SOURCE"; then
    bok "data directory restored"
  else
    bwarn "extraction failed"
    bcompose up -d neo4j
    return 1
  fi

  bcompose up -d neo4j
}

case "$METHOD" in
  dump) restore_dump || bdie "Neo4j restore FAILED" ;;
  cypher) restore_cypher || bdie "Neo4j restore FAILED" ;;
  datadir) restore_datadir || bdie "Neo4j restore FAILED" ;;
esac

# ---------------------------------------------------------------------------
# Verify
# ---------------------------------------------------------------------------
blog "waiting for neo4j to accept queries"
waited=0
until bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" 'RETURN 1;' >/dev/null 2>&1; do
  sleep 3
  waited=$((waited + 3))
  [[ "$waited" -lt 180 ]] || bdie "neo4j did not become queryable within 180s"
done

count() {
  bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" --format plain "$1" 2>/dev/null |
    tail -n1 | tr -dc '0-9'
}

NODES="$(count 'MATCH (n) RETURN count(n);')"
RELS="$(count 'MATCH ()-[r]->() RETURN count(r);')"
LABELS="$(bcompose exec -T neo4j cypher-shell -u "$NEO_USER" -p "${NEO4J_PASSWORD}" -d "$DB" --format plain \
  'CALL db.labels() YIELD label RETURN label;' 2>/dev/null | tail -n +2 | wc -l | tr -d ' ')"

printf "\n  nodes:         %s\n" "${NODES:-0}"
printf "  relationships: %s\n" "${RELS:-0}"
printf "  labels:        %s\n" "${LABELS:-0}"

if [[ "${NODES:-0}" -eq 0 ]]; then
  bwarn "the restored graph is EMPTY. Either the backup was empty, or the restore did not apply."
  bwarn "Phase 4 extraction can rebuild the graph from the documents in Postgres."
  exit 2
fi

printf "\n${_GREEN}Neo4j restore complete and verified.${_NC}\n"
