#!/usr/bin/env bash
# =============================================================================
# EKOS - Redis restore (Phase 6)
#
# Usage:
#   ./infrastructure/backup/restore-redis.sh --file <rdb.gz>
#   ./infrastructure/backup/restore-redis.sh --latest
#   ./infrastructure/backup/restore-redis.sh --latest --dry-run
#
# READ THIS BEFORE RESTORING REDIS
#
# In most incidents you should NOT restore Redis. Consider what the four logical
# databases hold:
#
#   db 0  cache/sessions   -> rebuilds on demand; restoring serves stale data
#   db 1/2 Celery          -> restoring REPLAYS Python tasks that already ran
#   db 3  BullMQ + lease   -> restoring REPLAYS workflow/notification/report jobs
#
# Replaying a completed job is not harmless: a notification job re-sends the
# email, and a workflow execution re-runs its actions. Since BullMQ jobs are keyed
# by id, a restored job that already completed will not be re-processed - but a
# job that was *in flight* when the snapshot was taken will run again.
#
# So the default recovery for a lost Redis is: start an empty Redis, restart the
# app, and let scheduled triggers fire again on their normal schedule. That loses
# only in-flight executions, which is usually cheaper than replaying a snapshot.
#
# Restore is the right call when:
#   * a large batch of queued work would take hours to re-trigger by hand, AND
#   * you have verified from the keyspace summary what was pending
#
# Redis must be STOPPED for this. It loads the RDB once at startup and holds the
# dataset in memory; replacing dump.rdb under a running server does nothing, and
# the next BGSAVE would overwrite the file you just restored.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

ARCHIVE=""
USE_LATEST=false
FORCE=false
DRY_RUN=false
FLUSH_CACHE=true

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
    --force)
      FORCE=true
      shift
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    # Keep the restored db 0 as well. Off by default: stale sessions and stale
    # cached query results are a worse outcome than a cold cache.
    --keep-cache)
      FLUSH_CACHE=false
      shift
      ;;
    -h | --help)
      sed -n '2,34p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

if [[ "$USE_LATEST" == true ]]; then
  ARCHIVE="$(find "$BACKUP_ROOT" -name 'redis-dump-*.rdb.gz*' ! -name '*.sha256' -type f \
    -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n1 | cut -d' ' -f2- || true)"
  [[ -n "$ARCHIVE" ]] || bdie "no Redis snapshot found under ${BACKUP_ROOT}"
fi

[[ -n "$ARCHIVE" ]] || bdie "specify --file <rdb.gz> or --latest"
[[ -f "$ARCHIVE" ]] || bdie "file not found: ${ARCHIVE}"

blog "snapshot: ${ARCHIVE}"

if [[ -f "${ARCHIVE}.sha256" ]]; then
  verify_checksum "$ARCHIVE" && bok "checksum ok" || bdie "CHECKSUM MISMATCH - refusing to restore"
fi

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

SOURCE="$ARCHIVE"
case "$SOURCE" in
  *.age)
    command -v age >/dev/null || bdie "'age' is required to decrypt this snapshot"
    age -d -i "${AGE_IDENTITY_FILE:-$HOME/.age/key.txt}" -o "${WORK_DIR}/dump.rdb.gz" "$SOURCE"
    SOURCE="${WORK_DIR}/dump.rdb.gz"
    ;;
  *.gpg)
    command -v gpg >/dev/null || bdie "'gpg' is required to decrypt this snapshot"
    gpg --batch --yes -o "${WORK_DIR}/dump.rdb.gz" -d "$SOURCE"
    SOURCE="${WORK_DIR}/dump.rdb.gz"
    ;;
esac

gunzip -c "$SOURCE" >"${WORK_DIR}/dump.rdb"

# Validate before touching the running instance.
if [[ "$(head -c 5 "${WORK_DIR}/dump.rdb")" != "REDIS" ]]; then
  bdie "file is not a valid RDB (missing REDIS magic header)"
fi
RDB_VERSION="$(head -c 9 "${WORK_DIR}/dump.rdb" | tail -c 4)"
blog "RDB version ${RDB_VERSION}, $(human_size "$(file_size "${WORK_DIR}/dump.rdb")")"

# Show the operator what was pending, if the summary was captured alongside it.
SUMMARY="$(dirname "$ARCHIVE")/$(basename "$ARCHIVE" | sed 's/^redis-dump-/redis-keyspace-/; s/\.rdb\.gz.*$/.txt/')"
if [[ -f "$SUMMARY" ]]; then
  blog "keyspace at snapshot time:"
  sed 's/^/    /' "$SUMMARY"
fi

if [[ "$DRY_RUN" == true ]]; then
  bok "dry run: the snapshot is a valid RDB. Nothing was changed."
  exit 0
fi

if [[ "$FORCE" != true ]]; then
  printf "\n${_YELLOW}This REPLACES the entire Redis dataset.${_NC}\n"
  printf "Queued jobs present in the snapshot but already completed since will not\n"
  printf "re-run (BullMQ keys by job id), but jobs that were IN FLIGHT will execute\n"
  printf "again - including notification sends and workflow actions.\n\n"
  printf "In most incidents an empty Redis is the better choice. See the header of\n"
  printf "this script.\n\n"
  printf "Type 'RESTORE redis' to proceed: "
  read -r answer
  [[ "$answer" == "RESTORE redis" ]] || bdie "aborted"
fi

# ---------------------------------------------------------------------------
# Stop the writers, then Redis itself
# ---------------------------------------------------------------------------
blog "stopping application containers"
bcompose stop api api-worker ai ai-worker >/dev/null 2>&1 || true

# Safety copy of the current dataset before replacing it.
SAFETY_DIR="${BACKUP_ROOT}/pre-restore"
mkdir -p "$SAFETY_DIR"
chmod 700 "$SAFETY_DIR"
SAFETY_FILE="${SAFETY_DIR}/pre-restore-redis-${TIMESTAMP}.rdb"
blog "taking a safety snapshot of the current dataset"
if bcompose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning bgsave' >/dev/null 2>&1; then
  sleep 3
  bcompose exec -T redis cat /data/dump.rdb >"$SAFETY_FILE" 2>/dev/null || true
fi
if [[ -s "$SAFETY_FILE" ]]; then
  gzip -f "$SAFETY_FILE"
  write_checksum "${SAFETY_FILE}.gz"
  bok "safety snapshot: ${SAFETY_FILE}.gz"
else
  rm -f "$SAFETY_FILE"
  bwarn "safety snapshot failed (continuing)"
fi

blog "stopping redis"
bcompose stop redis >/dev/null 2>&1 || true

restart_all() {
  blog "restarting redis and the application"
  bcompose up -d redis >/dev/null 2>&1 || bwarn "failed to start redis - CHECK MANUALLY"
  sleep 5
  bcompose up -d ai ai-worker api api-worker >/dev/null 2>&1 || bwarn "failed to restart services - CHECK MANUALLY"
}
trap 'restart_all; rm -rf "$WORK_DIR"' EXIT

# ---------------------------------------------------------------------------
# Replace the dataset
#
# The AOF must be removed as well. With appendonly yes, Redis loads the AOF and
# IGNORES dump.rdb entirely - so restoring only the RDB would appear to succeed
# and change nothing at all.
# ---------------------------------------------------------------------------
blog "removing the existing AOF (it takes precedence over the RDB on load)"
docker run --rm -v ekos_redis_data:/data alpine:3.20 \
  sh -c 'rm -rf /data/appendonlydir /data/appendonly.aof /data/dump.rdb' ||
  bdie "could not clear the existing Redis data"

blog "installing the restored RDB"
docker run --rm -i -v ekos_redis_data:/data alpine:3.20 \
  sh -c 'cat > /data/dump.rdb && chown 999:1000 /data/dump.rdb && chmod 644 /data/dump.rdb' \
  <"${WORK_DIR}/dump.rdb" ||
  bdie "could not write the restored RDB"

bok "RDB installed"

# ---------------------------------------------------------------------------
# Start Redis and verify
# ---------------------------------------------------------------------------
blog "starting redis"
bcompose up -d redis >/dev/null 2>&1

WAITED=0
until bcompose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning ping' 2>/dev/null | grep -q PONG; do
  sleep 3
  WAITED=$((WAITED + 3))
  [[ "$WAITED" -lt 120 ]] || bdie "redis did not become ready within 120s"
done
bok "redis is responding"

rcli() {
  bcompose exec -T redis sh -c "redis-cli -a \"\$REDIS_PASSWORD\" --no-auth-warning $*" 2>/dev/null
}

blog "restored keyspace:"
rcli info keyspace | tr -d '\r' | grep '^db' | sed 's/^/    /' || echo '    (empty)'

if [[ "$FLUSH_CACHE" == true ]]; then
  # Clearing db 0 is desirable: a restored session token can reference user state
  # that no longer matches, and stale cached query results are worse than a cold
  # cache.
  #
  # FLUSHDB and FLUSHALL are renamed to "" in infrastructure/redis/redis.conf, so
  # they cannot be called here. Deleting the keys individually via UNLINK in
  # batches achieves the same result without re-enabling a command that exists
  # purely to destroy data.
  blog "clearing db 0 (cache/sessions) via batched UNLINK"
  CLEARED="$(rcli -n 0 eval "\"
    local total = 0
    local cursor = '0'
    repeat
      local r = redis.call('SCAN', cursor, 'COUNT', 500)
      cursor = r[1]
      if #r[2] > 0 then
        redis.call('UNLINK', unpack(r[2]))
        total = total + #r[2]
      end
    until cursor == '0'
    return total
  \"" 0 | tr -dc '0-9')"
  bok "cleared ${CLEARED:-0} cache key(s) from db 0"
fi

blog "queue depths after restore:"
for q in workflow-execution report-generation notification-dispatch; do
  printf '    %-24s waiting=%s failed=%s\n' "$q" \
    "$(rcli -n 3 llen "bull:${q}:wait" | tr -dc '0-9')" \
    "$(rcli -n 3 zcard "bull:${q}:failed" | tr -dc '0-9')"
done

# The scheduler lease must NOT be restored: the recorded holder no longer exists,
# so a stale lease would block election until its TTL expires.
LEASE_KEY="${SCHEDULER_LEASE_KEY:-ekos:scheduler:leader}"
blog "clearing any restored scheduler lease so a fresh election happens immediately"
rcli -n 3 del "$LEASE_KEY" >/dev/null 2>&1 || true

restart_all
trap 'rm -rf "$WORK_DIR"' EXIT

blog "waiting for a scheduler leader to be elected"
sleep 20
LEADERS="$(bcompose exec -T api-worker curl -fsS --max-time 10 http://localhost:4001/metrics 2>/dev/null |
  grep '^ekos_scheduler_leader' | awk '{s+=$2} END {print s+0}')"
if [[ "${LEADERS:-0}" == "1" ]]; then
  bok "exactly one scheduler leader elected"
else
  bwarn "scheduler leader count is ${LEADERS:-0}; it may still be acquiring the lease"
fi

printf "\n${_GREEN}Redis restore complete.${_NC}\n"
bwarn "Monitor the queues: in-flight jobs from the snapshot will execute again."
