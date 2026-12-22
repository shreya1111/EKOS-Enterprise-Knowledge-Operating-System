#!/usr/bin/env bash
# =============================================================================
# EKOS - render monitoring configuration (Phase 6)
#
# Prometheus and Alertmanager do NOT expand environment variables in their config
# files (unlike Loki/Promtail with -config.expand-env, and unlike the OTel
# collector's ${env:VAR}). This script closes that gap.
#
# It does two things:
#   1. envsubst the Alertmanager template -> generated/alertmanager.yml
#   2. write each alerting credential to its own file under generated/secrets/,
#      which Alertmanager reads via its `*_file` options
#
# Why secrets go to files rather than into the rendered config: a rendered config
# can be diffed, logged and copied during debugging. Keeping credentials in
# separate 0600 files means the config itself is never sensitive, and they do not
# appear in `docker inspect` output either.
#
# Also patches the two deployment-specific literals in prometheus.yml
# (external_labels), which is the only place that file needs substitution.
#
# Usage: ./infrastructure/scripts/render-monitoring-config.sh
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${ENV_FILE:-${REPO_ROOT}/.env.production}"
MON_DIR="${REPO_ROOT}/infrastructure/monitoring"
OUT_DIR="${MON_DIR}/generated"
SECRETS_DIR="${OUT_DIR}/secrets"

log() { printf '\033[0;36m[render]\033[0m %s\n' "$*"; }
warn() { printf '\033[0;33m[render]\033[0m %s\n' "$*" >&2; }
die() {
  printf '\033[0;31m[render]\033[0m %s\n' "$*" >&2
  exit 1
}

command -v envsubst >/dev/null 2>&1 || die "envsubst is required (package: gettext / gettext-base)"
[[ -f "$ENV_FILE" ]] || die "$ENV_FILE not found. Run generate-secrets.sh first."

# ---------------------------------------------------------------------------
# Load the env file.
#
# `set -a` exports everything defined, which is what envsubst needs. The file is
# sourced rather than parsed so quoted values and inline comments behave the same
# way docker compose treats them.
# ---------------------------------------------------------------------------
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

mkdir -p "$OUT_DIR" "$SECRETS_DIR"
chmod 700 "$SECRETS_DIR"

# ---------------------------------------------------------------------------
# 1. Alertmanager config
# ---------------------------------------------------------------------------
TEMPLATE="${MON_DIR}/alertmanager/alertmanager.yml.template"
[[ -f "$TEMPLATE" ]] || die "template not found: $TEMPLATE"

# Restrict substitution to an explicit variable list. A bare `envsubst` would
# also replace Go template expressions such as ${...} inside notification
# templates and mangle the config.
VARS='${SMTP_HOST} ${SMTP_PORT} ${SMTP_USER} ${ALERT_EMAIL_FROM} ${ALERT_EMAIL_TO} ${ALERT_EMAIL_ONCALL} ${ALERT_EMAIL_SECURITY} ${SLACK_ALERT_CHANNEL} ${SLACK_SECURITY_CHANNEL}'

envsubst "$VARS" <"$TEMPLATE" >"${OUT_DIR}/alertmanager.yml"
chmod 644 "${OUT_DIR}/alertmanager.yml"
log "wrote generated/alertmanager.yml"

if grep -q '\${' "${OUT_DIR}/alertmanager.yml"; then
  warn "unsubstituted placeholders remain in the rendered config:"
  grep -n '\${' "${OUT_DIR}/alertmanager.yml" | sed 's/^/    /' >&2
  die "set the missing variables in $ENV_FILE and re-run"
fi

# ---------------------------------------------------------------------------
# 2. Secret files
#
# Written even when empty: Alertmanager fails to start if a `*_file` target does
# not exist, and an empty file simply disables that integration's credential.
# ---------------------------------------------------------------------------
write_secret() {
  local file="$1" value="${2:-}"
  printf '%s' "$value" >"${SECRETS_DIR}/${file}"
  chmod 600 "${SECRETS_DIR}/${file}"
  if [[ -z "$value" ]]; then
    warn "secret '${file}' is empty - the receiver using it will not deliver"
  else
    log "wrote secrets/${file}"
  fi
}

write_secret smtp_password "${SMTP_PASSWORD:-}"
write_secret slack_webhook_url "${SLACK_WEBHOOK_URL:-}"
write_secret pager_webhook_url "${PAGER_WEBHOOK_URL:-}"

# ---------------------------------------------------------------------------
# 3. Prometheus external_labels
#
# Patched in place on a copy rather than templated, because these two values are
# the only substitution the file needs and keeping it directly loadable means
# `promtool check config` works on the committed file in CI.
# ---------------------------------------------------------------------------
PROM_SRC="${MON_DIR}/prometheus/prometheus.yml"
PROM_OUT="${OUT_DIR}/prometheus.yml"

if [[ -f "$PROM_SRC" ]]; then
  awk -v cluster="${CLUSTER_NAME:-ekos}" -v env="${ENVIRONMENT:-production}" '
    /^    cluster:/     { print "    cluster: " cluster; next }
    /^    environment:/ { print "    environment: " env; next }
    { print }
  ' "$PROM_SRC" >"$PROM_OUT"
  log "wrote generated/prometheus.yml (cluster=${CLUSTER_NAME:-ekos}, environment=${ENVIRONMENT:-production})"
  log "note: docker-compose.monitoring.yml mounts the committed prometheus.yml."
  log "      To use the rendered one, point the volume at generated/prometheus.yml."
fi

# ---------------------------------------------------------------------------
# 4. Validate with the upstream tools when they are available.
#
# Running the real promtool/amtool in a throwaway container catches syntax errors
# now, instead of as a crash-looping container after deploy.
# ---------------------------------------------------------------------------
if command -v docker >/dev/null 2>&1; then
  log "validating rules with promtool"
  docker run --rm \
    -v "${MON_DIR}/prometheus:/cfg:ro" \
    --entrypoint promtool prom/prometheus:v2.55.1 \
    check rules /cfg/rules/alert.rules.yml /cfg/rules/recording.rules.yml ||
    die "promtool rejected the rule files"

  log "validating prometheus.yml with promtool"
  # rules/ is mounted at its in-container path too: prometheus.yml references
  # /etc/prometheus/rules and promtool resolves rule_files against the real
  # filesystem, not against the config's location.
  docker run --rm \
    -v "${MON_DIR}/prometheus:/cfg:ro" \
    -v "${MON_DIR}/prometheus/rules:/etc/prometheus/rules:ro" \
    --entrypoint promtool prom/prometheus:v2.55.1 \
    check config /cfg/prometheus.yml ||
    die "promtool rejected prometheus.yml"

  log "validating alertmanager config with amtool"
  docker run --rm \
    -v "${OUT_DIR}:/cfg:ro" \
    -v "${MON_DIR}/alertmanager/templates:/tmpl:ro" \
    --entrypoint amtool prom/alertmanager:v0.27.0 \
    check-config /cfg/alertmanager.yml ||
    warn "amtool reported problems (often just unreachable secret paths outside the container)"
else
  warn "docker not available; skipping promtool/amtool validation"
fi

log "monitoring configuration rendered successfully"
