#!/bin/sh
# =============================================================================
# EKOS Node API - container entrypoint
#
# Responsibilities (in order):
#   1. Wait for Postgres and Redis to accept connections.
#   2. Apply pending Prisma migrations with `migrate deploy`.
#   3. exec the container CMD as PID 1's child so signals propagate.
#
# IMPORTANT: `prisma migrate deploy` is the ONLY migration command used here.
# `prisma migrate dev` must never run against a deployed database: this schema
# is co-owned by Prisma (Phase 1/2/5 tables) and Alembic (Phase 3/4 `ai_*`
# tables), and `migrate dev` drift detection would offer to reset the whole
# `public` schema, dropping the Alembic-managed tables.
# =============================================================================
set -eu

log() { echo "[api-entrypoint] $*"; }

# ---------------------------------------------------------------------------
# Configuration (all overridable from the environment)
# ---------------------------------------------------------------------------
RUN_MIGRATIONS="${RUN_MIGRATIONS:-true}"
WAIT_FOR_DEPS="${WAIT_FOR_DEPS:-true}"
DEP_WAIT_TIMEOUT="${DEP_WAIT_TIMEOUT:-90}"
PRISMA_SCHEMA_DIR="${PRISMA_SCHEMA_DIR:-/app/apps/api}"

# ---------------------------------------------------------------------------
# Parse host:port out of a URL without needing extra tooling.
#   postgresql://user:pass@host:5432/db?x=y  ->  host 5432
# ---------------------------------------------------------------------------
url_host() {
  echo "$1" | sed -e 's|^[^/]*//||' -e 's|^.*@||' -e 's|[/?].*$||' -e 's|:.*$||'
}

url_port() {
  _hostport=$(echo "$1" | sed -e 's|^[^/]*//||' -e 's|^.*@||' -e 's|[/?].*$||')
  case "$_hostport" in
    *:*) echo "${_hostport##*:}" ;;
    *)   echo "$2" ;;
  esac
}

wait_for_tcp() {
  _name="$1"; _host="$2"; _port="$3"
  [ -n "$_host" ] || { log "skip wait for ${_name}: no host resolved"; return 0; }

  log "waiting for ${_name} at ${_host}:${_port} (timeout ${DEP_WAIT_TIMEOUT}s)"
  _elapsed=0
  while [ "$_elapsed" -lt "$DEP_WAIT_TIMEOUT" ]; do
    # BusyBox nc, which node:18-alpine provides at /usr/bin/nc. Deliberately not
    # /dev/tcp: that is a bash builtin and this runs under BusyBox ash, where it
    # silently fails and the loop would always fall through to the timeout.
    if nc -z "$_host" "$_port" 2>/dev/null; then
      log "${_name} is reachable"
      return 0
    fi
    sleep 2
    _elapsed=$((_elapsed + 2))
  done

  log "ERROR: timed out waiting for ${_name} at ${_host}:${_port}"
  return 1
}

if [ "$WAIT_FOR_DEPS" = "true" ]; then
  if [ -n "${DATABASE_URL:-}" ]; then
    wait_for_tcp "postgres" "$(url_host "$DATABASE_URL")" "$(url_port "$DATABASE_URL" 5432)"
  fi
  if [ -n "${REDIS_URL:-}" ]; then
    wait_for_tcp "redis" "$(url_host "$REDIS_URL")" "$(url_port "$REDIS_URL" 6379)"
  fi
fi

# ---------------------------------------------------------------------------
# Schema migrations
#
# Only ONE container in the deployment should own migrations. Worker and
# scheduler containers set RUN_MIGRATIONS=false so they never race the API.
# ---------------------------------------------------------------------------
if [ "$RUN_MIGRATIONS" = "true" ]; then
  log "applying Prisma migrations (migrate deploy)"
  cd "$PRISMA_SCHEMA_DIR"
  npx --no-install prisma migrate deploy
  node /app/apps/api/dist/bootstrap/seed.js --roles-only
  log "migrations applied"
  cd /app
else
  log "RUN_MIGRATIONS=false - skipping migrations"
fi

log "starting: $*"
exec "$@"
