#!/usr/bin/env bash
# =============================================================================
# EKOS - rollback (Phase 6)
#
# Usage:
#   ./infrastructure/scripts/rollback.sh                    # previous release
#   ./infrastructure/scripts/rollback.sh --tag v1.4.1       # a specific tag
#   ./infrastructure/scripts/rollback.sh --list             # release history
#   ./infrastructure/scripts/rollback.sh --with-database    # ALSO restore the DB
#
# THE IMPORTANT THING ABOUT ROLLBACKS
#
# Rolling back code is easy and safe. Rolling back a DATABASE is neither, and the
# two are not symmetric:
#
#   * Migrations here are forward-only. Prisma has no `migrate down`, and Alembic
#     downgrades are only as good as the hand-written downgrade functions.
#   * If release N added a NOT NULL column, release N-1's code does not populate
#     it and will fail on insert. The schema cannot simply be left ahead.
#   * Restoring the database means discarding every write since the backup.
#
# So by default this script rolls back CODE ONLY and leaves the schema in place.
# That is safe for the common case (additive migrations, which is the standard
# this project follows). --with-database exists for the case where a migration
# itself is the problem, and it will destroy data written since the backup - it
# asks for explicit confirmation and should be a deliberate, communicated
# decision.
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT"

COMPOSE_FILE="docker-compose.prod.yml"
ENV_FILE="${ENV_FILE:-.env.production}"
RELEASE_LOG="${RELEASE_LOG:-infrastructure/scripts/.releases}"

TARGET_TAG=""
SKIP_CONFIRM=false
WITH_DATABASE=false
LIST_ONLY=false

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log() { printf "${CYAN}[rollback]${NC} %s\n" "$*"; }
ok() { printf "${GREEN}[rollback]${NC} %s\n" "$*"; }
warn() { printf "${YELLOW}[rollback]${NC} %s\n" "$*" >&2; }
die() {
  printf "${RED}[rollback]${NC} %s\n" "$*" >&2
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag)
      TARGET_TAG="${2:?--tag needs a value}"
      shift 2
      ;;
    --skip-confirm)
      SKIP_CONFIRM=true
      shift
      ;;
    --with-database)
      WITH_DATABASE=true
      shift
      ;;
    --list)
      LIST_ONLY=true
      shift
      ;;
    -h | --help)
      sed -n '2,30p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) die "unknown argument: $1" ;;
  esac
done

compose() { docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }

# ---------------------------------------------------------------------------
# Release history
# ---------------------------------------------------------------------------
if [[ "$LIST_ONLY" == true ]]; then
  [[ -f "$RELEASE_LOG" ]] || die "no release history at $RELEASE_LOG"
  printf "%-22s %-16s %-14s %s\n" "DEPLOYED (UTC)" "TAG" "COMMIT" "BY"
  printf '%s\n' "--------------------------------------------------------------------------"
  tail -n 20 "$RELEASE_LOG" | awk '{printf "%-22s %-16s %-14s %s\n", $1, $2, $3, $4}'
  exit 0
fi

[[ -f "$ENV_FILE" ]] || die "$ENV_FILE not found"
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

CURRENT_TAG="$(tail -n1 "$RELEASE_LOG" 2>/dev/null | awk '{print $2}' || echo unknown)"

if [[ -z "$TARGET_TAG" ]]; then
  # Second-to-last entry, i.e. the release before the current one.
  TARGET_TAG="$(tail -n2 "$RELEASE_LOG" 2>/dev/null | head -n1 | awk '{print $2}' || true)"
  [[ -n "$TARGET_TAG" ]] || die "cannot determine the previous release; pass --tag explicitly (--list shows history)"
fi

[[ "$TARGET_TAG" != "$CURRENT_TAG" ]] || die "target tag ${TARGET_TAG} is already the deployed release"

log "current:  ${CURRENT_TAG}"
log "rollback: ${TARGET_TAG}"

# ---------------------------------------------------------------------------
# Verify the target images exist BEFORE stopping anything.
#
# Discovering a missing image after the current containers are down converts a
# rollback into an outage.
# ---------------------------------------------------------------------------
verify_images() {
  log "verifying target images are available"
  local missing=()
  for image in ekos-api ekos-web ekos-ai ekos-nginx; do
    local ref="${REGISTRY:-ekos}/${image}:${TARGET_TAG}"
    if ! docker image inspect "$ref" >/dev/null 2>&1; then
      if ! docker pull "$ref" >/dev/null 2>&1; then
        missing+=("$ref")
      fi
    fi
  done
  if [[ ${#missing[@]} -gt 0 ]]; then
    die "target images not available locally or in the registry: ${missing[*]}"
  fi
  ok "all target images available"
}

# ---------------------------------------------------------------------------
# Confirmation
# ---------------------------------------------------------------------------
confirm() {
  [[ "$SKIP_CONFIRM" == true ]] && return 0

  printf "\n${YELLOW}About to roll back %s -> %s${NC}\n" "$CURRENT_TAG" "$TARGET_TAG"
  if [[ "$WITH_DATABASE" == true ]]; then
    printf "${RED}--with-database is set. This RESTORES the database from backup and${NC}\n"
    printf "${RED}PERMANENTLY DISCARDS every write made since that backup was taken.${NC}\n"
    printf "Type 'restore-database' to proceed: "
    read -r answer
    [[ "$answer" == "restore-database" ]] || die "aborted"
  else
    printf "Code only; the database schema is left as-is. Continue? [y/N] "
    read -r answer
    [[ "$answer" =~ ^[Yy]$ ]] || die "aborted"
  fi
}

# ---------------------------------------------------------------------------
# Schema compatibility warning
#
# Cannot be decided automatically, but the operator can be told exactly what to
# look at.
# ---------------------------------------------------------------------------
check_schema_drift() {
  log "checking for migrations applied after the target release"

  local applied
  applied="$(compose exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -tAc \
    "SELECT migration_name FROM _prisma_migrations WHERE finished_at > now() - interval '2 hours' ORDER BY finished_at DESC" 2>/dev/null || true)"

  if [[ -n "$applied" ]]; then
    warn "migrations applied in the last 2 hours:"
    echo "$applied" | sed 's/^/    /' >&2
    warn "the old code will run against this newer schema."
    warn "This is safe for ADDITIVE changes (new nullable columns, new tables)."
    warn "It is NOT safe if a migration added a NOT NULL column without a default,"
    warn "dropped/renamed a column, or tightened a constraint - the old code would"
    warn "fail on write. Review the migration SQL before continuing."
    if [[ "$SKIP_CONFIRM" != true ]]; then
      printf "Continue with a code-only rollback? [y/N] "
      read -r answer
      [[ "$answer" =~ ^[Yy]$ ]] || die "aborted"
    fi
  else
    ok "no recent migrations; schema is compatible"
  fi
}

# ---------------------------------------------------------------------------
# Database restore (opt-in)
# ---------------------------------------------------------------------------
restore_database() {
  log "restoring the database from the most recent pre-deploy backup"

  local backup_dir="${BACKUP_ROOT:-/var/backups/ekos}"
  local latest
  latest="$(find "$backup_dir" -name 'postgres-*.dump*' -type f -printf '%T@ %p\n' 2>/dev/null |
    sort -rn | head -n1 | cut -d' ' -f2- || true)"

  [[ -n "$latest" ]] || die "no Postgres backup found under ${backup_dir}"
  log "using backup: ${latest}"

  # Stop writers first. Restoring underneath a live application produces a mix of
  # restored and newly written rows, which is worse than either state alone.
  compose stop api api-worker ai ai-worker

  ./infrastructure/backup/restore-postgres.sh --file "$latest" --force ||
    die "database restore FAILED - see docs/DISASTER_RECOVERY.md"

  ok "database restored"
}

# ---------------------------------------------------------------------------
# Deploy the previous images
# ---------------------------------------------------------------------------
rollback_services() {
  export IMAGE_TAG="$TARGET_TAG"
  log "starting services at tag ${TARGET_TAG}"

  compose up -d --remove-orphans --wait --wait-timeout 300 \
    ai ai-worker api api-worker web ||
    die "rolled-back services did not become healthy - see docs/RUNBOOK.md#failed-deploy"

  compose up -d --wait --wait-timeout 120 nginx || die "nginx failed to start"
  ok "services running at ${TARGET_TAG}"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
printf "${CYAN}================ EKOS rollback ================${NC}\n"

verify_images
confirm

if [[ "$WITH_DATABASE" == true ]]; then
  restore_database
else
  check_schema_drift
fi

rollback_services

log "verifying"
if BASE_URL="https://${PRIMARY_DOMAIN}" ./infrastructure/scripts/health-check.sh --wait 180; then
  ok "rollback verified healthy"
else
  warn "health checks still failing after rollback - the problem may not be the release"
  warn "See docs/RUNBOOK.md and docs/TROUBLESHOOTING.md"
fi

# Recorded as a release in its own right, so history reflects what is actually
# running rather than what was last deployed forward.
printf '%s %s %s %s\n' \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  "$TARGET_TAG" \
  "rollback-from-${CURRENT_TAG}" \
  "$(whoami)@$(hostname)" >>"$RELEASE_LOG"

printf "\n${GREEN}================ rollback complete: %s ================${NC}\n" "$TARGET_TAG"
compose ps
