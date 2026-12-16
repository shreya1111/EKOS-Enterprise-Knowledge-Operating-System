#!/usr/bin/env bash
# =============================================================================
# EKOS - production deployment (Phase 6)
#
# Usage:
#   ./infrastructure/scripts/deploy.sh                       # deploy current tag
#   ./infrastructure/scripts/deploy.sh --tag v1.4.2          # deploy a tag
#   ./infrastructure/scripts/deploy.sh --build               # build locally first
#   ./infrastructure/scripts/deploy.sh --no-backup           # skip pre-backup
#   ./infrastructure/scripts/deploy.sh --dry-run             # validate only
#
# Sequence:
#   preflight -> backup -> pull/build -> validate -> migrate -> rolling restart
#   -> health check -> record release   (rollback automatically on failure)
#
# Two decisions worth understanding:
#
#  * A database backup is taken BEFORE migrations, not after. Prisma migrations
#    are forward-only; if one half-applies, the backup is the only way back. The
#    --no-backup flag exists for repeated staging deploys, not for production.
#
#  * Migrations run in a ONE-OFF container, not by relying on the api service
#    entrypoint. That way a migration failure aborts the deploy while the OLD
#    containers are still serving traffic, instead of leaving new containers
#    crash-looping against a half-migrated schema.
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT"

COMPOSE_FILE="docker-compose.prod.yml"
MONITORING_FILE="docker-compose.monitoring.yml"
ENV_FILE="${ENV_FILE:-.env.production}"
RELEASE_LOG="${RELEASE_LOG:-infrastructure/scripts/.releases}"

DO_BACKUP=true
DO_BUILD=false
DO_PUSH=false
DRY_RUN=false
DEPLOY_MONITORING=true
TAG=""

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log() { printf "${CYAN}[deploy]${NC} %s\n" "$*"; }
ok() { printf "${GREEN}[deploy]${NC} %s\n" "$*"; }
warn() { printf "${YELLOW}[deploy]${NC} %s\n" "$*" >&2; }
die() {
  printf "${RED}[deploy]${NC} %s\n" "$*" >&2
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag)
      TAG="${2:?--tag needs a value}"
      shift 2
      ;;
    --build)
      DO_BUILD=true
      shift
      ;;
    --push)
      DO_PUSH=true
      shift
      ;;
    --no-backup)
      DO_BACKUP=false
      shift
      ;;
    --no-monitoring)
      DEPLOY_MONITORING=false
      shift
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    -h | --help)
      sed -n '2,24p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) die "unknown argument: $1" ;;
  esac
done

compose() { docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }

# ---------------------------------------------------------------------------
# 1. Preflight
# ---------------------------------------------------------------------------
preflight() {
  log "preflight checks"

  command -v docker >/dev/null || die "docker not found"
  docker compose version >/dev/null 2>&1 || die "docker compose v2 plugin not found"
  docker info >/dev/null 2>&1 || die "cannot talk to the Docker daemon"

  [[ -f "$ENV_FILE" ]] || die "$ENV_FILE not found. Run: ./infrastructure/scripts/generate-secrets.sh"

  # World-readable credentials on a shared host are a real finding, not a nit.
  local perms
  perms="$(stat -c '%a' "$ENV_FILE" 2>/dev/null || stat -f '%A' "$ENV_FILE" 2>/dev/null || echo '600')"
  [[ "$perms" == "600" ]] || warn "$ENV_FILE has mode ${perms}; expected 600. Fix with: chmod 600 $ENV_FILE"

  # Refuse to deploy with placeholder credentials still in place.
  if grep -qE '^[A-Z_]+=CHANGE_ME' "$ENV_FILE"; then
    printf "${RED}Unset REQUIRED values in %s:${NC}\n" "$ENV_FILE" >&2
    grep -nE '^[A-Z_]+=CHANGE_ME' "$ENV_FILE" | sed 's/^/    /' >&2
    die "fill these in before deploying"
  fi

  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a

  for required in POSTGRES_PASSWORD REDIS_PASSWORD NEO4J_PASSWORD JWT_SECRET JWT_REFRESH_SECRET SAMBANOVA_API_KEY PRIMARY_DOMAIN; do
    [[ -n "${!required:-}" ]] || die "required variable ${required} is empty in ${ENV_FILE}"
  done

  [[ "${JWT_SECRET}" != "${JWT_REFRESH_SECRET}" ]] ||
    die "JWT_SECRET and JWT_REFRESH_SECRET are identical - a refresh token would be accepted as an access token"

  # Disk headroom. A deploy pulls new images while the old ones are still
  # present, so it roughly doubles image storage for the duration.
  local avail_gb
  avail_gb="$(df -BG --output=avail / 2>/dev/null | tail -n1 | tr -dc '0-9' || echo 999)"
  if [[ "${avail_gb:-999}" -lt 10 ]]; then
    die "only ${avail_gb}GB free on / - a deploy needs headroom for both image sets. Run: docker system prune"
  fi
  ok "preflight passed (${avail_gb}GB free)"
}

# ---------------------------------------------------------------------------
# 2. Resolve the image tag
# ---------------------------------------------------------------------------
resolve_tag() {
  if [[ -z "$TAG" ]]; then
    if git rev-parse --short HEAD >/dev/null 2>&1; then
      TAG="$(git rev-parse --short HEAD)"
      log "no --tag given; using git SHA ${TAG}"
    else
      TAG="${IMAGE_TAG:-latest}"
      warn "not a git checkout; using IMAGE_TAG=${TAG}"
    fi
  fi

  export IMAGE_TAG="$TAG"
  GIT_COMMIT="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
  export GIT_COMMIT

  # Record the tag currently deployed, before it is replaced. rollback.sh reads
  # this file, so it must be written before anything changes.
  PREVIOUS_TAG="$(tail -n1 "$RELEASE_LOG" 2>/dev/null | awk '{print $2}' || true)"
  log "deploying tag=${IMAGE_TAG} (previous=${PREVIOUS_TAG:-none})"
}

# ---------------------------------------------------------------------------
# 3. Backup
# ---------------------------------------------------------------------------
take_backup() {
  if [[ "$DO_BACKUP" != true ]]; then
    warn "skipping pre-deploy backup (--no-backup)"
    return
  fi

  # Nothing to back up on the very first deploy.
  if ! compose ps --services --filter status=running 2>/dev/null | grep -q postgres; then
    log "postgres not running; skipping pre-deploy backup (first deploy?)"
    return
  fi

  log "taking pre-deploy backup"
  if ./infrastructure/backup/backup-all.sh --tag "predeploy-${IMAGE_TAG}"; then
    ok "backup complete"
  else
    die "pre-deploy backup FAILED. Refusing to run migrations without a restore point."
  fi
}

# ---------------------------------------------------------------------------
# 4. Build / pull images
# ---------------------------------------------------------------------------
build_or_pull() {
  if [[ "$DO_BUILD" == true ]]; then
    log "building images locally"
    compose build --pull
    if [[ "$DO_PUSH" == true ]]; then
      log "pushing images to ${REGISTRY:-ekos}"
      compose push
    fi
  else
    log "pulling images at tag ${IMAGE_TAG}"
    # A missing tag in the registry must fail here, not halfway through the
    # rolling restart with some replicas on the new tag and some on the old.
    compose pull --quiet || die "image pull failed for tag ${IMAGE_TAG}"
  fi
  ok "images ready"
}

# ---------------------------------------------------------------------------
# 5. Validate configuration
# ---------------------------------------------------------------------------
validate_config() {
  log "validating compose configuration"
  compose config -q || die "docker-compose.prod.yml is invalid"

  if [[ "$DEPLOY_MONITORING" == true ]]; then
    log "rendering monitoring configuration"
    ./infrastructure/scripts/render-monitoring-config.sh || die "monitoring config render failed"
    docker compose -f "$MONITORING_FILE" --env-file "$ENV_FILE" config -q ||
      die "docker-compose.monitoring.yml is invalid"
  fi

  # `nginx -t` inside a throwaway container: catches a bad proxy config now
  # rather than as a crash-looping edge after the restart.
  log "validating the edge nginx configuration"
  compose build nginx >/dev/null 2>&1 || true
  if ! docker run --rm --entrypoint /bin/sh \
    -e PRIMARY_DOMAIN="${PRIMARY_DOMAIN}" \
    "${REGISTRY:-ekos}/ekos-nginx:${IMAGE_TAG}" \
    -c '/docker-entrypoint.sh nginx -t' 2>&1 | tail -n 5; then
    warn "nginx -t reported problems (review the output above)"
  fi
  ok "configuration valid"
}

# ---------------------------------------------------------------------------
# 6. Migrations
#
# Run in a one-off container so a failure aborts while the OLD stack is still
# serving. See the header note.
# ---------------------------------------------------------------------------
run_migrations() {
  log "starting datastores"
  compose up -d postgres redis neo4j
  log "waiting for postgres"
  local waited=0
  until compose exec -T postgres pg_isready -U "${POSTGRES_USER}" >/dev/null 2>&1; do
    sleep 3
    waited=$((waited + 3))
    [[ "$waited" -lt 120 ]] || die "postgres did not become ready within 120s"
  done

  log "applying Prisma migrations (migrate deploy)"
  # `migrate deploy` only, never `migrate dev`: this schema is co-owned with
  # Alembic, and migrate dev's drift detection would offer to reset the whole
  # public schema and drop every ai_* table.
  compose run --rm --no-deps \
    -e RUN_MIGRATIONS=false \
    -w /app/apps/api \
    api npx --no-install prisma migrate deploy ||
    die "Prisma migration failed. The old stack is still running; investigate before retrying."

  log "applying Alembic migrations (upgrade head)"
  compose run --rm --no-deps \
    -e RUN_MIGRATIONS=false \
    ai alembic upgrade head ||
    die "Alembic migration failed. The old stack is still running; investigate before retrying."

  ok "migrations applied"
}

# ---------------------------------------------------------------------------
# 7. Rolling restart
# ---------------------------------------------------------------------------
rolling_deploy() {
  log "deploying application services"

  # Backend before edge so nginx never proxies to a container that is still
  # starting. --wait blocks until healthchecks pass.
  compose up -d --remove-orphans --wait --wait-timeout 300 \
    ai ai-worker api api-worker web ||
    die "application services failed to become healthy"

  log "deploying the edge"
  compose up -d --wait --wait-timeout 120 nginx || die "nginx failed to start"

  if [[ "$DEPLOY_MONITORING" == true ]]; then
    log "deploying the monitoring stack"
    docker compose -f "$MONITORING_FILE" --env-file "$ENV_FILE" up -d --remove-orphans ||
      warn "monitoring stack failed to start (the application is unaffected)"

    # Reload rather than restart: a restart drops Prometheus's in-memory WAL
    # state and the recording-rule history the dashboards read.
    docker compose -f "$MONITORING_FILE" --env-file "$ENV_FILE" \
      exec -T prometheus wget -q -O- --post-data='' http://localhost:9090/-/reload >/dev/null 2>&1 &&
      log "prometheus configuration reloaded" || true
  fi

  ok "services deployed"
}

# ---------------------------------------------------------------------------
# 8. Verify, with automatic rollback
# ---------------------------------------------------------------------------
verify() {
  log "running health checks"
  if BASE_URL="https://${PRIMARY_DOMAIN}" ./infrastructure/scripts/health-check.sh --wait 240; then
    ok "health checks passed"
    return 0
  fi

  warn "health checks FAILED"
  if [[ -n "${PREVIOUS_TAG:-}" ]]; then
    warn "rolling back to ${PREVIOUS_TAG}"
    ./infrastructure/scripts/rollback.sh --tag "$PREVIOUS_TAG" --skip-confirm ||
      die "ROLLBACK ALSO FAILED - manual intervention required. See docs/RUNBOOK.md#failed-deploy"
    die "deploy failed and was rolled back to ${PREVIOUS_TAG}"
  fi
  die "deploy failed and there is no previous release to roll back to. See docs/RUNBOOK.md#failed-deploy"
}

# ---------------------------------------------------------------------------
# 9. Record the release
# ---------------------------------------------------------------------------
record_release() {
  mkdir -p "$(dirname "$RELEASE_LOG")"
  printf '%s %s %s %s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    "$IMAGE_TAG" \
    "${GIT_COMMIT:0:12}" \
    "$(whoami)@$(hostname)" >>"$RELEASE_LOG"
  ok "release recorded: ${IMAGE_TAG}"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
printf "${CYAN}================ EKOS deploy ================${NC}\n"

preflight
resolve_tag

if [[ "$DRY_RUN" == true ]]; then
  validate_config
  ok "dry run complete - nothing was deployed"
  exit 0
fi

take_backup
build_or_pull
validate_config
run_migrations
rolling_deploy
verify
record_release

printf "\n${GREEN}================ deploy complete ================${NC}\n"
compose ps
printf "\nApplication: https://%s\n" "${PRIMARY_DOMAIN}"
printf "Grafana:     %s\n" "${GRAFANA_ROOT_URL:-http://localhost:3001}"
printf "Rollback:    ./infrastructure/scripts/rollback.sh --tag %s\n" "${PREVIOUS_TAG:-<tag>}"
