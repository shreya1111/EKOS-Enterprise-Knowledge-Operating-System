#!/usr/bin/env bash
# =============================================================================
# EKOS - secret generation (Phase 6)
#
# Fills every CHANGE_ME placeholder in .env.production with cryptographically
# random values.
#
# Usage:
#   ./infrastructure/scripts/generate-secrets.sh                 # in place
#   ./infrastructure/scripts/generate-secrets.sh --force         # regenerate all
#   ./infrastructure/scripts/generate-secrets.sh --print         # stdout only
#
# Design notes:
#   * `openssl rand` is used, never $RANDOM or date-based seeds: $RANDOM is a
#     16-bit PRNG and entirely predictable for key material.
#   * Existing non-placeholder values are preserved unless --force is given.
#     Regenerating JWT_SECRET invalidates every issued token and logs all users
#     out; regenerating POSTGRES_PASSWORD without also rotating it in the running
#     database locks the application out entirely.
#   * Base64 output is made URL-safe (no +/=) so values are safe to paste into
#     connection strings without escaping.
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${ENV_FILE:-${REPO_ROOT}/.env.production}"
TEMPLATE_FILE="${REPO_ROOT}/.env.production.example"

FORCE=false
PRINT_ONLY=false

for arg in "$@"; do
  case "$arg" in
    --force) FORCE=true ;;
    --print) PRINT_ONLY=true ;;
    -h | --help)
      sed -n '2,25p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      exit 2
      ;;
  esac
done

command -v openssl >/dev/null 2>&1 || {
  echo "ERROR: openssl is required" >&2
  exit 1
}

log() { printf '\033[0;36m[secrets]\033[0m %s\n' "$*"; }
warn() { printf '\033[0;33m[secrets]\033[0m %s\n' "$*" >&2; }

# URL-safe base64 of N random bytes.
rand_b64() {
  openssl rand -base64 "${1:-48}" | tr -d '\n=' | tr '+/' '-_'
}

# Alphanumeric only. Used for database passwords, because some clients and shell
# wrappers mishandle punctuation inside connection URLs.
rand_alnum() {
  LC_ALL=C openssl rand -base64 "$((${1:-32} * 2))" | LC_ALL=C tr -dc 'A-Za-z0-9' | head -c "${1:-32}"
}

# ---------------------------------------------------------------------------
# The secrets this script owns: NAME:generator:length
# ---------------------------------------------------------------------------
SECRETS=(
  "POSTGRES_PASSWORD:alnum:32"
  "POSTGRES_EXPORTER_PASSWORD:alnum:32"
  "REDIS_PASSWORD:alnum:40"
  "NEO4J_PASSWORD:alnum:32"
  # 64 bytes: HS256 keys should be at least as long as the hash output, and JWTs
  # are the primary authentication boundary.
  "JWT_SECRET:b64:64"
  "JWT_REFRESH_SECRET:b64:64"
  "SECRET_KEY:b64:64"
  "WEBHOOK_TRIGGER_SECRET:b64:48"
  "GRAFANA_ADMIN_PASSWORD:alnum:28"
  "GRAFANA_DB_PASSWORD:alnum:32"
  "CHROMA_AUTH_TOKEN:b64:32"
)

generate_value() {
  local kind="$1" len="$2"
  case "$kind" in
    b64) rand_b64 "$len" ;;
    alnum) rand_alnum "$len" ;;
    *)
      echo "unknown generator: $kind" >&2
      exit 1
      ;;
  esac
}

if [[ "$PRINT_ONLY" == true ]]; then
  log "generated values (not written to disk):"
  for entry in "${SECRETS[@]}"; do
    IFS=':' read -r name kind len <<<"$entry"
    printf '%s=%s\n' "$name" "$(generate_value "$kind" "$len")"
  done
  exit 0
fi

# ---------------------------------------------------------------------------
# Bootstrap the env file from the template if needed.
# ---------------------------------------------------------------------------
if [[ ! -f "$ENV_FILE" ]]; then
  [[ -f "$TEMPLATE_FILE" ]] || {
    echo "ERROR: neither $ENV_FILE nor $TEMPLATE_FILE exists" >&2
    exit 1
  }
  log "creating $ENV_FILE from template"
  cp "$TEMPLATE_FILE" "$ENV_FILE"
fi

# 0600 before writing anything: the file is about to contain every credential in
# the system, and a default-umask 0644 would expose it to any local account.
chmod 600 "$ENV_FILE"

# Timestamped backup so a --force run is recoverable.
BACKUP="${ENV_FILE}.bak.$(date +%Y%m%d%H%M%S)"
cp "$ENV_FILE" "$BACKUP"
chmod 600 "$BACKUP"
log "backed up existing env to $(basename "$BACKUP")"

current_value() {
  # Last occurrence wins, matching dotenv/compose precedence.
  grep -E "^${1}=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- || true
}

set_value() {
  local name="$1" value="$2"
  if grep -qE "^${name}=" "$ENV_FILE"; then
    # `|` delimiter and a temp file: base64 output can contain `/`, and in-place
    # sed differs between GNU and BSD.
    awk -v k="$name" -v v="$value" -F= '
      BEGIN { OFS="=" }
      $1 == k { print k "=" v; next }
      { print }
    ' "$ENV_FILE" >"${ENV_FILE}.tmp"
    mv "${ENV_FILE}.tmp" "$ENV_FILE"
    chmod 600 "$ENV_FILE"
  else
    printf '%s=%s\n' "$name" "$value" >>"$ENV_FILE"
  fi
}

generated=0
skipped=0

for entry in "${SECRETS[@]}"; do
  IFS=':' read -r name kind len <<<"$entry"
  existing="$(current_value "$name")"

  if [[ "$FORCE" == false && -n "$existing" && "$existing" != CHANGE_ME* ]]; then
    skipped=$((skipped + 1))
    continue
  fi

  set_value "$name" "$(generate_value "$kind" "$len")"
  log "generated ${name}"
  generated=$((generated + 1))
done

log "done: ${generated} generated, ${skipped} preserved"

# ---------------------------------------------------------------------------
# Post-checks that catch the mistakes that actually happen.
# ---------------------------------------------------------------------------
if [[ "$(current_value JWT_SECRET)" == "$(current_value JWT_REFRESH_SECRET)" ]]; then
  warn "JWT_SECRET and JWT_REFRESH_SECRET are identical - a refresh token would be accepted as an access token. Re-run with --force."
  exit 1
fi

remaining="$(grep -cE '=CHANGE_ME' "$ENV_FILE" || true)"
if [[ "$remaining" -gt 0 ]]; then
  warn "${remaining} CHANGE_ME placeholder(s) remain (API keys, SMTP, domains). These require real values and cannot be generated:"
  grep -nE '=CHANGE_ME' "$ENV_FILE" | sed 's/=.*/=CHANGE_ME/' | sed 's/^/    /' >&2
fi

if [[ "$FORCE" == true ]]; then
  warn "--force rotated existing secrets. Before deploying:"
  warn "  1. ALTER USER for the new Postgres password, or the app cannot connect"
  warn "  2. update the Redis/Neo4j passwords in those services"
  warn "  3. rotating JWT_SECRET logs out every active session"
fi
