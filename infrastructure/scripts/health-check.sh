#!/usr/bin/env bash
# =============================================================================
# EKOS - post-deploy health verification (Phase 6)
#
# Exit code is the contract: 0 = healthy, 1 = unhealthy. deploy.sh calls this and
# triggers an automatic rollback on non-zero, so every check here must be
# deterministic and free of false positives.
#
# Usage:
#   ./infrastructure/scripts/health-check.sh                # full check
#   ./infrastructure/scripts/health-check.sh --wait 300     # wait for healthy
#   ./infrastructure/scripts/health-check.sh --quick        # containers + probes
#   BASE_URL=https://ekos.example.com ./health-check.sh     # check via the edge
# =============================================================================
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-${REPO_ROOT}/docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-${REPO_ROOT}/.env.production}"

WAIT_SECONDS=0
QUICK=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --wait)
      WAIT_SECONDS="${2:-180}"
      shift 2
      ;;
    --quick)
      QUICK=true
      shift
      ;;
    -h | --help)
      sed -n '2,14p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

PASS=0
FAIL=0
WARN=0

pass() {
  printf "  ${GREEN}PASS${NC}  %s\n" "$1"
  PASS=$((PASS + 1))
}
fail() {
  printf "  ${RED}FAIL${NC}  %s\n" "$1"
  FAIL=$((FAIL + 1))
}
warn() {
  printf "  ${YELLOW}WARN${NC}  %s\n" "$1"
  WARN=$((WARN + 1))
}
section() { printf "\n${CYAN}==> %s${NC}\n" "$1"; }

compose() {
  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"
}

# Run a command inside a service container. Used so probes hit the container's
# own listener rather than depending on published host ports (there are none for
# the datastores in production).
in_service() {
  local svc="$1"
  shift
  compose exec -T "$svc" "$@" 2>/dev/null
}

# ---------------------------------------------------------------------------
# 1. Containers
# ---------------------------------------------------------------------------
check_containers() {
  section "Container state"

  local services
  services="$(compose ps --services 2>/dev/null)" || {
    fail "cannot read compose services (is the stack up?)"
    return
  }

  while read -r svc; do
    [[ -n "$svc" ]] || continue

    local state health
    state="$(compose ps --format '{{.State}}' "$svc" 2>/dev/null | head -n1)"
    health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' \
      "$(compose ps -q "$svc" 2>/dev/null | head -n1)" 2>/dev/null || echo 'unknown')"

    if [[ "$state" != running* ]]; then
      fail "${svc}: state=${state:-missing}"
      continue
    fi

    case "$health" in
      healthy) pass "${svc}: running, healthy" ;;
      none) pass "${svc}: running (no healthcheck defined)" ;;
      starting) warn "${svc}: running, healthcheck still starting" ;;
      *) fail "${svc}: running but health=${health}" ;;
    esac
  done <<<"$services"

  # Restart loops: a container can be "running" while crash-looping, and that
  # looks healthy in `ps` output between restarts.
  local looping
  looping="$(docker ps --filter "label=logging=promtail" --format '{{.Names}}' 2>/dev/null | while read -r name; do
    local restarts
    restarts="$(docker inspect --format '{{.RestartCount}}' "$name" 2>/dev/null || echo 0)"
    [[ "${restarts:-0}" -gt 3 ]] && echo "${name}(${restarts})"
  done)"
  if [[ -n "$looping" ]]; then
    fail "containers with >3 restarts: ${looping//$'\n'/ }"
  else
    pass "no container restart loops detected"
  fi
}

# ---------------------------------------------------------------------------
# 2. Application probes
# ---------------------------------------------------------------------------
check_probes() {
  section "Application probes"

  # Liveness
  if in_service api curl -fsS --max-time 10 http://localhost:4000/health/live >/dev/null; then
    pass "api /health/live"
  else
    fail "api /health/live"
  fi

  # Readiness, including the component breakdown so a failure is self-explaining.
  local ready
  ready="$(in_service api curl -fsS --max-time 15 http://localhost:4000/health/ready)"
  if [[ -n "$ready" ]] && echo "$ready" | grep -qE '"status":"(healthy|degraded)"'; then
    if echo "$ready" | grep -q '"status":"degraded"'; then
      warn "api /health/ready reports degraded: $(echo "$ready" | tr -d '\n' | cut -c1-300)"
    else
      pass "api /health/ready"
    fi
  else
    fail "api /health/ready: ${ready:-no response}"
  fi

  # Queue health lives on the worker's ops listener.
  local queue
  queue="$(in_service api-worker curl -fsS --max-time 15 http://localhost:4001/health/queue)"
  if [[ -n "$queue" ]] && echo "$queue" | grep -qE '"status":"(healthy|degraded)"'; then
    pass "api-worker /health/queue"
  else
    fail "api-worker /health/queue: ${queue:-no response}"
  fi

  if in_service ai curl -fsS --max-time 15 http://localhost:8000/health >/dev/null; then
    pass "ai /health"
  else
    fail "ai /health"
  fi

  local ai_ready
  ai_ready="$(in_service ai curl -fsS --max-time 20 http://localhost:8000/health/ready)"
  if echo "${ai_ready:-}" | grep -q '"status":"healthy"'; then
    pass "ai /health/ready"
  elif echo "${ai_ready:-}" | grep -q '"status":"degraded"'; then
    # Expected and acceptable: api/main.py degrades graph/agent endpoints rather
    # than failing startup when Neo4j is unavailable.
    warn "ai /health/ready degraded: $(echo "$ai_ready" | grep -o '"degraded":\[[^]]*\]' || echo 'see response')"
  else
    fail "ai /health/ready: ${ai_ready:-no response}"
  fi

  if in_service web curl -fsS --max-time 10 http://localhost:8080/healthz >/dev/null; then
    pass "web /healthz"
  else
    fail "web /healthz"
  fi

  if in_service nginx curl -fsS --max-time 10 http://localhost/nginx-health >/dev/null; then
    pass "nginx /nginx-health"
  else
    fail "nginx /nginx-health"
  fi
}

# ---------------------------------------------------------------------------
# 3. Datastores
# ---------------------------------------------------------------------------
check_datastores() {
  section "Datastores"

  if in_service postgres pg_isready -U "${POSTGRES_USER:-ekos}" >/dev/null; then
    pass "postgres accepting connections"
  else
    fail "postgres not ready"
  fi

  # Both migration owners must have applied cleanly. A partially migrated schema
  # is the most dangerous post-deploy state: the app starts and then fails at
  # runtime on a missing column.
  local prisma_failed
  prisma_failed="$(in_service postgres psql -U "${POSTGRES_USER:-ekos}" -d "${POSTGRES_DB:-ekos}" -tAc \
    "SELECT count(*) FROM _prisma_migrations WHERE finished_at IS NULL" 2>/dev/null || echo 'ERR')"
  case "$prisma_failed" in
    0) pass "prisma migrations all applied" ;;
    ERR) warn "could not read _prisma_migrations (table may not exist yet)" ;;
    *) fail "${prisma_failed} prisma migration(s) not finished" ;;
  esac

  # Phase 3/4 Alembic-managed tables must still be present: a mistaken
  # `prisma migrate dev` would have dropped them.
  local ai_tables
  ai_tables="$(in_service postgres psql -U "${POSTGRES_USER:-ekos}" -d "${POSTGRES_DB:-ekos}" -tAc \
    "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name LIKE 'ai_%'" 2>/dev/null || echo 'ERR')"
  if [[ "$ai_tables" =~ ^[0-9]+$ ]] && [[ "$ai_tables" -ge 13 ]]; then
    pass "alembic-managed ai_* tables present (${ai_tables})"
  else
    fail "expected >=13 ai_* tables, found ${ai_tables}"
  fi

  if in_service redis sh -c 'redis-cli -a "$REDIS_PASSWORD" ping' 2>/dev/null | grep -q PONG; then
    pass "redis responding to PING"
  else
    fail "redis not responding"
  fi

  if in_service neo4j wget -q --spider http://localhost:7474; then
    pass "neo4j HTTP endpoint up"
  else
    warn "neo4j unreachable (graph/agent endpoints will be degraded, not down)"
  fi
}

# ---------------------------------------------------------------------------
# 4. Metrics endpoints
# ---------------------------------------------------------------------------
check_metrics() {
  section "Metrics endpoints"

  if in_service api curl -fsS --max-time 10 http://localhost:4000/metrics | grep -q '^ekos_build_info'; then
    pass "api /metrics exposing ekos_* series"
  else
    fail "api /metrics not exposing expected series"
  fi

  if in_service ai curl -fsS --max-time 15 http://localhost:8000/metrics | grep -q '^ekos_ai_build_info'; then
    pass "ai /metrics exposing ekos_ai_* series"
  else
    fail "ai /metrics not exposing expected series"
  fi

  # Exactly one scheduler leader across the fleet. Both 0 and >1 are real faults.
  local leaders total=0
  leaders="$(compose exec -T api-worker curl -fsS --max-time 10 http://localhost:4001/metrics 2>/dev/null |
    grep '^ekos_scheduler_leader' | awk '{print $2}')"
  while read -r v; do
    [[ -n "$v" ]] && total=$(awk -v a="$total" -v b="$v" 'BEGIN{print a+b}')
  done <<<"$leaders"
  if [[ "${total%.*}" == "1" ]]; then
    pass "exactly one cron scheduler leader"
  else
    warn "scheduler leader total is ${total:-0} (expected 1; may still be acquiring the lease)"
  fi
}

# ---------------------------------------------------------------------------
# 5. External reachability through the edge (optional)
# ---------------------------------------------------------------------------
check_external() {
  [[ -n "${BASE_URL:-}" ]] || return 0
  section "External reachability (${BASE_URL})"

  # -k because a bootstrap self-signed certificate is a valid intermediate state;
  # certificate validity is monitored separately by the blackbox tls_connect probe.
  if curl -fsSk --max-time 15 "${BASE_URL}/health" >/dev/null; then
    pass "${BASE_URL}/health"
  else
    fail "${BASE_URL}/health"
  fi

  if curl -fsSk --max-time 15 "${BASE_URL}/" >/dev/null; then
    pass "${BASE_URL}/ (SPA)"
  else
    fail "${BASE_URL}/ (SPA)"
  fi

  # /metrics must NOT be publicly reachable.
  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' -k --max-time 10 "${BASE_URL}/metrics" || echo 000)"
  if [[ "$code" == "403" || "$code" == "404" ]]; then
    pass "/metrics correctly blocked from the public edge (${code})"
  else
    fail "/metrics is publicly reachable (HTTP ${code}) - check METRICS_ALLOW_CIDR"
  fi

  # HTTP must redirect to HTTPS.
  local http_url="${BASE_URL/https:/http:}"
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "${http_url}/" || echo 000)"
  if [[ "$code" == "301" || "$code" == "308" ]]; then
    pass "HTTP redirects to HTTPS (${code})"
  else
    warn "HTTP did not redirect (HTTP ${code})"
  fi
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

run_all() {
  PASS=0
  FAIL=0
  WARN=0
  check_containers
  check_probes
  if [[ "$QUICK" == false ]]; then
    check_datastores
    check_metrics
    check_external
  fi
}

if [[ "$WAIT_SECONDS" -gt 0 ]]; then
  deadline=$((SECONDS + WAIT_SECONDS))
  attempt=1
  while :; do
    printf "\n${CYAN}### Health attempt %d (%ds remaining)${NC}\n" "$attempt" "$((deadline - SECONDS))"
    run_all
    [[ "$FAIL" -eq 0 ]] && break
    if [[ $SECONDS -ge $deadline ]]; then
      printf "\n${RED}Timed out waiting for a healthy stack${NC}\n"
      break
    fi
    sleep 15
    attempt=$((attempt + 1))
  done
else
  run_all
fi

printf "\n${CYAN}==> Summary${NC}\n"
printf "  passed:  %d\n  warnings: %d\n  failed:  %d\n" "$PASS" "$WARN" "$FAIL"

if [[ "$FAIL" -gt 0 ]]; then
  printf "${RED}Health check FAILED${NC}\n"
  exit 1
fi
printf "${GREEN}Health check PASSED${NC}\n"
exit 0
