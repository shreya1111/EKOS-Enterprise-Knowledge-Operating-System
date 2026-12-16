#!/usr/bin/env bash
# =============================================================================
# EKOS - Redis backup (Phase 6)
#
# Usage:
#   ./infrastructure/backup/backup-redis.sh
#   ./infrastructure/backup/backup-redis.sh --dir /path --tag predeploy-abc123
#
# WHY REDIS IS BACKED UP AT ALL
#
# This instance is not purely a cache. Only db 0 is disposable:
#
#   db 0  Node cache / sessions        disposable, rebuilds on demand
#   db 1  Celery broker                queued Python ingestion tasks
#   db 2  Celery result backend
#   db 3  BullMQ queues                queued workflow / notification / report
#                                      jobs, plus the scheduler lease
#
# Losing db 1 or db 3 means losing queued work that exists nowhere else. A
# workflow execution row is only created once a worker picks the job up, so a
# pending job is not recoverable from Postgres.
#
# METHOD: BGSAVE, then copy the RDB.
#
# BGSAVE forks and writes a point-in-time snapshot without blocking clients. The
# AOF (appendfsync everysec) is the crash-durability mechanism and stays inside
# the container; the RDB is the portable artefact worth shipping offsite.
#
# CONSISTENCY NOTE: the snapshot is point-in-time per BGSAVE, but it is NOT
# coordinated with the Postgres dump. A job could therefore appear in the Redis
# backup while its workflow row is absent from the Postgres backup, or vice
# versa. That is acceptable: BullMQ jobs are idempotent at the trigger level and
# a replayed job either re-executes or is skipped as non-published. Do not treat
# this artefact as a transactional companion to the database dump.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

TARGET_DIR=""
LABEL="$TIMESTAMP"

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
    -h | --help)
      sed -n '2,34p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

[[ -n "$TARGET_DIR" ]] || TARGET_DIR="$(backup_dir_for "$(backup_tier)" "$LABEL")"
mkdir -p "$TARGET_DIR"
[[ -f "${TARGET_DIR}/MANIFEST.json" ]] || manifest_init "$TARGET_DIR"

if ! bcompose ps --services --filter status=running 2>/dev/null | grep -qx redis; then
  bwarn "redis is not running; skipping"
  manifest_add "$TARGET_DIR" "redis" "${TARGET_DIR}/redis-skipped" "skipped" "service not running"
  exit 0
fi

# `redis-cli -a` inside the container; the password comes from the container's own
# environment so it never appears in this script's process list on the host.
rcli() {
  bcompose exec -T redis sh -c "redis-cli -a \"\$REDIS_PASSWORD\" --no-auth-warning $*" 2>/dev/null
}

# ---------------------------------------------------------------------------
# Inventory, so a restore can be sanity-checked against it
# ---------------------------------------------------------------------------
blog "collecting keyspace inventory"
KEYSPACE="$(rcli info keyspace | tr -d '\r' | grep '^db' || echo 'no databases populated')"
echo "$KEYSPACE" | sed 's/^/    /'

# ---------------------------------------------------------------------------
# BGSAVE
#
# `LASTSAVE` before and after is how completion is detected: BGSAVE returns
# immediately, and polling the changing timestamp is the only reliable signal
# that the fork finished writing.
# ---------------------------------------------------------------------------
LAST_BEFORE="$(rcli lastsave | tr -dc '0-9')"
blog "triggering BGSAVE"

if ! rcli bgsave | grep -qi 'background saving started'; then
  # A BGSAVE already in progress is not an error; fall through to the wait loop.
  bwarn "BGSAVE did not report 'started' (one may already be running)"
fi

WAITED=0
TIMEOUT="${REDIS_BGSAVE_TIMEOUT:-120}"
while [[ "$WAITED" -lt "$TIMEOUT" ]]; do
  LAST_NOW="$(rcli lastsave | tr -dc '0-9')"
  if [[ -n "$LAST_NOW" && "$LAST_NOW" != "$LAST_BEFORE" ]]; then
    bok "BGSAVE completed"
    break
  fi
  sleep 2
  WAITED=$((WAITED + 2))
done

if [[ "$WAITED" -ge "$TIMEOUT" ]]; then
  bdie "BGSAVE did not complete within ${TIMEOUT}s"
fi

# `rdb_last_bgsave_status:err` means the snapshot failed even though LASTSAVE
# moved. `stop-writes-on-bgsave-error yes` in redis.conf makes this loud, but
# check explicitly rather than shipping a bad file.
BGSAVE_STATUS="$(rcli info persistence | tr -d '\r' | grep '^rdb_last_bgsave_status:' | cut -d: -f2)"
if [[ "$BGSAVE_STATUS" != "ok" ]]; then
  bdie "Redis reports rdb_last_bgsave_status=${BGSAVE_STATUS:-unknown}; refusing to ship this snapshot"
fi

# ---------------------------------------------------------------------------
# Copy the RDB out
# ---------------------------------------------------------------------------
RDB_FILE="${TARGET_DIR}/redis-dump-${TIMESTAMP}.rdb"
blog "copying dump.rdb out of the container"

if ! bcompose exec -T redis cat /data/dump.rdb >"$RDB_FILE" 2>/dev/null; then
  rm -f "$RDB_FILE"
  bdie "could not read /data/dump.rdb"
fi

# An RDB always begins with the magic string "REDIS" followed by a 4-digit
# version. Checking it catches a truncated or empty copy immediately.
if [[ "$(head -c 5 "$RDB_FILE")" != "REDIS" ]]; then
  rm -f "$RDB_FILE"
  bdie "copied file is not a valid RDB (missing REDIS magic header)"
fi

gzip -f "$RDB_FILE"
RDB_FILE="${RDB_FILE}.gz"
write_checksum "$RDB_FILE"
FINAL_RDB="$(maybe_encrypt "$RDB_FILE")"
[[ "$FINAL_RDB" == "$RDB_FILE" ]] || write_checksum "$FINAL_RDB"

manifest_add "$TARGET_DIR" "redis" "$FINAL_RDB" "ok" \
  "method=bgsave+rdb; $(echo "$KEYSPACE" | tr '\n' ' ')"

bok "Redis backup complete: $(human_size "$(file_size "$FINAL_RDB")")"

# ---------------------------------------------------------------------------
# Keyspace summary as plain text
#
# During a recovery the first question is "how much queued work was pending?".
# Reading a text file answers it without loading the RDB into a scratch Redis.
# ---------------------------------------------------------------------------
INFO_FILE="${TARGET_DIR}/redis-keyspace-${TIMESTAMP}.txt"
{
  echo "# Redis keyspace at ${TIMESTAMP}"
  echo
  echo "$KEYSPACE"
  echo
  echo "# BullMQ queue depths (db 3)"
  for q in workflow-execution report-generation notification-dispatch; do
    waiting="$(rcli -n 3 llen "bull:${q}:wait" | tr -dc '0-9')"
    failed="$(rcli -n 3 zcard "bull:${q}:failed" | tr -dc '0-9')"
    printf '  %-24s waiting=%s failed=%s\n' "$q" "${waiting:-0}" "${failed:-0}"
  done
  echo
  echo "# Scheduler lease"
  printf '  holder=%s ttl=%s\n' \
    "$(rcli -n 3 get "${SCHEDULER_LEASE_KEY:-ekos:scheduler:leader}" | tr -d '\r')" \
    "$(rcli -n 3 ttl "${SCHEDULER_LEASE_KEY:-ekos:scheduler:leader}" | tr -dc '0-9-')"
  echo
  echo "# Memory"
  rcli info memory | tr -d '\r' | grep -E '^(used_memory_human|used_memory_peak_human|maxmemory_human|mem_fragmentation_ratio):' | sed 's/^/  /'
} >"$INFO_FILE" 2>/dev/null || true

if [[ -s "$INFO_FILE" ]]; then
  write_checksum "$INFO_FILE"
  manifest_add "$TARGET_DIR" "redis-keyspace" "$INFO_FILE" "ok" "human-readable keyspace and queue depth summary"
fi
