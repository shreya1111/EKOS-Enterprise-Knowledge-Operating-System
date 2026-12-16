#!/usr/bin/env bash
# =============================================================================
# EKOS backup - shared helpers (Phase 6)
#
# Sourced by every backup-*.sh and restore-*.sh script. Not executable on its own.
#
# Layout produced under $BACKUP_ROOT:
#   /var/backups/ekos/
#     daily/2026-07-29T02-00-00Z/
#       postgres-ekos-2026-07-29T02-00-00Z.dump.gz
#       postgres-globals-...sql.gz
#       neo4j-...dump.gz
#       chromadb-...tar.gz
#       config-...tar.gz
#       MANIFEST.json          <- what was captured, sizes, checksums
#     weekly/... monthly/...
#
# A MANIFEST.json is written for every run. Without it a restore is guesswork:
# you cannot tell whether an archive is complete, which database version produced
# it, or whether the file is intact.
# =============================================================================

# Guard against direct execution.
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  echo "backup-common.sh is a library; source it instead of running it." >&2
  exit 1
fi

set -euo pipefail

BACKUP_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKUP_ENV_FILE="${ENV_FILE:-${BACKUP_REPO_ROOT}/.env.production}"
BACKUP_COMPOSE_FILE="${COMPOSE_FILE:-${BACKUP_REPO_ROOT}/docker-compose.prod.yml}"

if [[ -f "$BACKUP_ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$BACKUP_ENV_FILE"
  set +a
fi

BACKUP_ROOT="${BACKUP_ROOT:-/var/backups/ekos}"
RETENTION_DAILY="${BACKUP_RETENTION_DAILY:-7}"
RETENTION_WEEKLY="${BACKUP_RETENTION_WEEKLY:-4}"
RETENTION_MONTHLY="${BACKUP_RETENTION_MONTHLY:-12}"

# UTC everywhere. Local timestamps make backups sort incorrectly across a DST
# boundary and become ambiguous in incident timelines.
TIMESTAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"

_RED='\033[0;31m'
_GREEN='\033[0;32m'
_YELLOW='\033[0;33m'
_CYAN='\033[0;36m'
_NC='\033[0m'

blog() { printf "${_CYAN}[backup]${_NC} %s\n" "$*"; }
bok() { printf "${_GREEN}[backup]${_NC} %s\n" "$*"; }
bwarn() { printf "${_YELLOW}[backup]${_NC} %s\n" "$*" >&2; }
bdie() {
  printf "${_RED}[backup]${_NC} %s\n" "$*" >&2
  exit 1
}

bcompose() { docker compose -f "$BACKUP_COMPOSE_FILE" --env-file "$BACKUP_ENV_FILE" "$@"; }

# ---------------------------------------------------------------------------
# Decide which tier this run belongs to.
#
# Grandfather-father-son: one schedule produces all three tiers by promoting the
# first run of a week/month, rather than running three separate jobs that would
# each dump the database again.
# ---------------------------------------------------------------------------
backup_tier() {
  local dom dow
  dom="$(date -u +%d)"
  dow="$(date -u +%u)" # 1 = Monday
  if [[ "$dom" == "01" ]]; then
    echo monthly
  elif [[ "$dow" == "7" ]]; then
    echo weekly
  else
    echo daily
  fi
}

# Resolve (and create) the destination directory for this run.
backup_dir_for() {
  local tier="${1:-$(backup_tier)}"
  local label="${2:-$TIMESTAMP}"
  local dir="${BACKUP_ROOT}/${tier}/${label}"
  mkdir -p "$dir"
  # 0700: backups contain full document text and password hashes.
  chmod 700 "$dir"
  echo "$dir"
}

# ---------------------------------------------------------------------------
# Checksums
#
# Written next to every artefact and recorded in the manifest. Silent bit rot in
# a backup you never verify is the classic way to discover, during an outage,
# that you have no usable backup at all.
# ---------------------------------------------------------------------------
write_checksum() {
  local file="$1"
  local dir base
  dir="$(dirname "$file")"
  base="$(basename "$file")"
  (cd "$dir" && sha256sum "$base" >"${base}.sha256")
}

verify_checksum() {
  local file="$1"
  [[ -f "${file}.sha256" ]] || {
    bwarn "no checksum file for $(basename "$file")"
    return 1
  }
  (cd "$(dirname "$file")" && sha256sum -c "$(basename "$file").sha256" >/dev/null 2>&1)
}

human_size() {
  local bytes="${1:-0}"
  awk -v b="$bytes" 'BEGIN {
    split("B KB MB GB TB", u, " ");
    i = 1;
    while (b >= 1024 && i < 5) { b /= 1024; i++ }
    printf "%.1f%s", b, u[i]
  }'
}

file_size() { stat -c '%s' "$1" 2>/dev/null || stat -f '%z' "$1" 2>/dev/null || echo 0; }

# ---------------------------------------------------------------------------
# Optional at-rest encryption.
#
# Backups leaving the host without encryption is a data-protection problem, not a
# theoretical one: they contain every document's extracted text plus bcrypt
# password hashes. Uses `age` when available, falls back to gpg.
# ---------------------------------------------------------------------------
maybe_encrypt() {
  local file="$1"
  local recipient="${BACKUP_ENCRYPTION_RECIPIENT:-}"
  [[ -n "$recipient" ]] || {
    echo "$file"
    return 0
  }

  if command -v age >/dev/null 2>&1; then
    age -r "$recipient" -o "${file}.age" "$file" && rm -f "$file"
    echo "${file}.age"
  elif command -v gpg >/dev/null 2>&1; then
    gpg --batch --yes --trust-model always -r "$recipient" -o "${file}.gpg" -e "$file" && rm -f "$file"
    echo "${file}.gpg"
  else
    bwarn "BACKUP_ENCRYPTION_RECIPIENT is set but neither age nor gpg is installed; leaving ${file} UNENCRYPTED"
    echo "$file"
  fi
}

# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------
manifest_init() {
  local dir="$1"
  cat >"${dir}/MANIFEST.json" <<JSON
{
  "backup_id": "${TIMESTAMP}",
  "created_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "hostname": "$(hostname)",
  "environment": "${ENVIRONMENT:-production}",
  "image_tag": "${IMAGE_TAG:-unknown}",
  "encrypted": $([[ -n "${BACKUP_ENCRYPTION_RECIPIENT:-}" ]] && echo true || echo false),
  "components": []
}
JSON
}

# Append a component record. Uses python3 when available for correct JSON, and a
# text fallback otherwise so a missing interpreter cannot fail the backup itself.
manifest_add() {
  local dir="$1" name="$2" file="$3" status="${4:-ok}" note="${5:-}"
  local size checksum=""
  size="$(file_size "$file" 2>/dev/null || echo 0)"
  [[ -f "${file}.sha256" ]] && checksum="$(awk '{print $1}' "${file}.sha256")"

  if command -v python3 >/dev/null 2>&1; then
    python3 - "$dir/MANIFEST.json" "$name" "$(basename "$file")" "$size" "$checksum" "$status" "$note" <<'PY'
import json, sys
path, name, filename, size, checksum, status, note = sys.argv[1:8]
with open(path) as fh:
    data = json.load(fh)
data["components"].append({
    "name": name,
    "file": filename,
    "size_bytes": int(size or 0),
    "sha256": checksum or None,
    "status": status,
    "note": note or None,
})
with open(path, "w") as fh:
    json.dump(data, fh, indent=2)
    fh.write("\n")
PY
  else
    printf '%s|%s|%s|%s|%s|%s\n' "$name" "$(basename "$file")" "$size" "$checksum" "$status" "$note" \
      >>"${dir}/MANIFEST.txt"
  fi
}

# ---------------------------------------------------------------------------
# Retention
#
# Deletes only inside the tier directory it is given, and only directories whose
# name matches the timestamp pattern - so a stray file in $BACKUP_ROOT is never
# removed by a glob.
# ---------------------------------------------------------------------------
prune_tier() {
  local tier="$1" keep="$2"
  local dir="${BACKUP_ROOT}/${tier}"
  [[ -d "$dir" ]] || return 0

  local -a all
  mapfile -t all < <(find "$dir" -maxdepth 1 -mindepth 1 -type d \
    -regextype posix-extended -regex '.*/[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}-[0-9]{2}-[0-9]{2}Z.*' |
    sort -r)

  local total=${#all[@]}
  [[ "$total" -gt "$keep" ]] || {
    blog "${tier}: ${total} backup(s), keeping ${keep} - nothing to prune"
    return 0
  }

  local i
  for ((i = keep; i < total; i++)); do
    blog "pruning ${tier}/$(basename "${all[$i]}")"
    rm -rf -- "${all[$i]}"
  done
  bok "${tier}: pruned $((total - keep)) old backup(s)"
}

prune_all() {
  prune_tier daily "$RETENTION_DAILY"
  prune_tier weekly "$RETENTION_WEEKLY"
  prune_tier monthly "$RETENTION_MONTHLY"
}

# ---------------------------------------------------------------------------
# Off-host copy
#
# A backup on the same host as the database protects against corruption and
# operator error, but NOT against losing the host. Any real deployment needs this.
# ---------------------------------------------------------------------------
upload_offsite() {
  local dir="$1"
  local bucket="${BACKUP_S3_BUCKET:-}"
  [[ -n "$bucket" ]] || {
    bwarn "BACKUP_S3_BUCKET not set - backups are LOCAL ONLY and will be lost with the host"
    return 0
  }

  command -v aws >/dev/null 2>&1 || {
    bwarn "aws CLI not installed; skipping offsite upload"
    return 0
  }

  local prefix="${BACKUP_S3_PREFIX:-ekos}"
  local tier_name base_name dest
  tier_name="$(basename "$(dirname "$dir")")"
  base_name="$(basename "$dir")"
  dest="s3://${bucket}/${prefix}/${tier_name}/${base_name}/"
  blog "uploading to ${dest}"
  if aws s3 sync "$dir" "$dest" --only-show-errors \
    --storage-class "${BACKUP_S3_STORAGE_CLASS:-STANDARD_IA}"; then
    bok "offsite upload complete"
  else
    # A failed upload must not mark the whole backup as failed - the local copy is
    # still valid and useful.
    bwarn "offsite upload FAILED; the local copy is intact"
    return 1
  fi
}

# Confirm a service is running before trying to dump from it.
require_service() {
  local svc="$1"
  bcompose ps --services --filter status=running 2>/dev/null | grep -qx "$svc" ||
    bdie "service '${svc}' is not running; cannot take a backup"
}
