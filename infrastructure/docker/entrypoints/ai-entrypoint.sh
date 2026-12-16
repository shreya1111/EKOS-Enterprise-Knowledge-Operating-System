#!/bin/sh
# =============================================================================
# EKOS Python AI service - container entrypoint
#
# Responsibilities:
#   1. Wait for Postgres / Redis / Neo4j to accept connections.
#   2. Apply Alembic migrations (owner of the `ai_*` tables) when enabled.
#   3. exec the container CMD (uvicorn, or a Celery worker).
#
# Alembic and Prisma manage disjoint sets of tables in the same database.
# `RUN_MIGRATIONS` is enabled on exactly one container so concurrent
# `alembic upgrade head` runs cannot contend for the version table.
# =============================================================================
set -eu

log() { echo "[ai-entrypoint] $*"; }

RUN_MIGRATIONS="${RUN_MIGRATIONS:-true}"
WAIT_FOR_DEPS="${WAIT_FOR_DEPS:-true}"
DEP_WAIT_TIMEOUT="${DEP_WAIT_TIMEOUT:-120}"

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
    if python -c "
import socket, sys
s = socket.socket()
s.settimeout(2)
try:
    s.connect(('${_host}', ${_port}))
except Exception:
    sys.exit(1)
finally:
    s.close()
" 2>/dev/null; then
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
  if [ -n "${NEO4J_URI:-}" ]; then
    # Neo4j is intentionally non-fatal: api/main.py degrades graph/agent
    # endpoints to 503 instead of failing startup (Phase 1-3 keeps working).
    wait_for_tcp "neo4j" "$(url_host "$NEO4J_URI")" "$(url_port "$NEO4J_URI" 7687)" || \
      log "WARN: Neo4j not reachable; graph/agent endpoints will start degraded"
  fi
fi

if [ "$RUN_MIGRATIONS" = "true" ]; then
  log "applying Alembic migrations (upgrade head)"
  alembic upgrade head
  # Older document tables predate Alembic. Initialize missing tables once.
  python -c "from models import init_db; init_db()"
  log "migrations applied"
else
  log "RUN_MIGRATIONS=false - skipping migrations"
fi

log "starting: $*"
exec "$@"
