#!/usr/bin/env bash
# =============================================================================
# EKOS - configuration and workflow-data backup (Phase 6)
#
# Usage:
#   ./infrastructure/backup/backup-config.sh
#   ./infrastructure/backup/backup-config.sh --dir /path --tag predeploy-abc123
#   ./infrastructure/backup/backup-config.sh --include-secrets    # see warning
#
# WHAT AND WHY
#
# Restoring the databases is not enough to bring the platform back. You also need
# the configuration that describes HOW to run it, and a few artefacts that live
# outside the databases:
#
#   1. Infrastructure as code - compose files, nginx/monitoring/postgres/redis
#      configuration, deployment scripts. Normally in git, but a restore may have
#      to happen before anyone can reach the repository.
#   2. TLS certificates and DH parameters. Reissuable, but that takes an ACME
#      round trip and DNS that resolves to the new host.
#   3. Generated reports (Phase 5) on the api_storage volume. Not reproducible
#      once the underlying data has moved on.
#   4. Workflow definitions, exported as JSON. They live in Postgres, so the dump
#      already covers them - this is a human-readable secondary copy that can be
#      inspected or re-imported selectively without restoring a whole database.
#
# SECRETS
#
# .env.production is EXCLUDED by default. It holds every credential in plaintext,
# and copying it into an unencrypted archive is how a backup becomes the weakest
# link in the system. --include-secrets exists for a true DR bundle and REQUIRES
# BACKUP_ENCRYPTION_RECIPIENT to be set; otherwise it refuses to run.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

TARGET_DIR=""
LABEL="$TIMESTAMP"
INCLUDE_SECRETS=false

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
    --include-secrets)
      INCLUDE_SECRETS=true
      shift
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

if [[ "$INCLUDE_SECRETS" == true && -z "${BACKUP_ENCRYPTION_RECIPIENT:-}" ]]; then
  bdie "--include-secrets requires BACKUP_ENCRYPTION_RECIPIENT to be set. Refusing to write credentials to an unencrypted archive."
fi

# ---------------------------------------------------------------------------
# 1. Infrastructure as code
# ---------------------------------------------------------------------------
CONFIG_ARCHIVE="${TARGET_DIR}/config-${TIMESTAMP}.tar.gz"

INCLUDE_PATHS=(
  docker-compose.prod.yml
  docker-compose.monitoring.yml
  docker-compose.yml
  .env.production.example
  infrastructure/
  apps/api/prisma/schema.prisma
  apps/api/prisma/migrations/
  apps/ai/alembic/
  apps/ai/alembic.ini
  apps/ai/requirements.txt
  package.json
  package-lock.json
  turbo.json
)

EXCLUDES=(
  --exclude='infrastructure/monitoring/generated/secrets'
  --exclude='infrastructure/scripts/.releases'
  --exclude='*.log'
  --exclude='node_modules'
  --exclude='__pycache__'
)

if [[ "$INCLUDE_SECRETS" == true ]]; then
  bwarn "including .env.production and rendered secrets - the archive WILL be encrypted"
  INCLUDE_PATHS+=(.env.production)
  # Drop the exclusion so the rendered Alertmanager secrets are captured too.
  EXCLUDES=(--exclude='*.log' --exclude='node_modules' --exclude='__pycache__')
fi

blog "archiving infrastructure configuration"
EXISTING=()
for path in "${INCLUDE_PATHS[@]}"; do
  [[ -e "${BACKUP_REPO_ROOT}/${path}" ]] && EXISTING+=("$path")
done

if tar -czf "$CONFIG_ARCHIVE" -C "$BACKUP_REPO_ROOT" "${EXCLUDES[@]}" "${EXISTING[@]}" 2>/dev/null; then
  bok "config archive: $(human_size "$(file_size "$CONFIG_ARCHIVE")")"
else
  rm -f "$CONFIG_ARCHIVE"
  bdie "configuration backup FAILED"
fi

write_checksum "$CONFIG_ARCHIVE"
FINAL_CONFIG="$(maybe_encrypt "$CONFIG_ARCHIVE")"
[[ "$FINAL_CONFIG" == "$CONFIG_ARCHIVE" ]] || write_checksum "$FINAL_CONFIG"
manifest_add "$TARGET_DIR" "config" "$FINAL_CONFIG" "ok" "secrets_included=${INCLUDE_SECRETS}"

# ---------------------------------------------------------------------------
# 2. TLS material
# ---------------------------------------------------------------------------
if docker volume inspect ekos_nginx_ssl >/dev/null 2>&1; then
  TLS_ARCHIVE="${TARGET_DIR}/tls-${TIMESTAMP}.tar.gz"
  blog "archiving TLS certificates and DH parameters"
  if docker run --rm -v ekos_nginx_ssl:/ssl:ro alpine:3.20 \
    tar -czf - -C /ssl . >"$TLS_ARCHIVE" 2>/dev/null; then
    write_checksum "$TLS_ARCHIVE"
    # Contains private keys. Encrypt when a recipient is configured; warn loudly
    # otherwise rather than failing, since the certificate is reissuable.
    FINAL_TLS="$(maybe_encrypt "$TLS_ARCHIVE")"
    if [[ "$FINAL_TLS" == "$TLS_ARCHIVE" ]]; then
      bwarn "TLS archive contains PRIVATE KEYS and is not encrypted (set BACKUP_ENCRYPTION_RECIPIENT)"
    else
      write_checksum "$FINAL_TLS"
    fi
    manifest_add "$TARGET_DIR" "tls" "$FINAL_TLS" "ok" "private keys included"
    bok "TLS material archived"
  else
    rm -f "$TLS_ARCHIVE"
    bwarn "TLS archive failed (non-fatal; certificates are reissuable)"
  fi
fi

# ---------------------------------------------------------------------------
# 3. Generated reports (Phase 5)
# ---------------------------------------------------------------------------
if docker volume inspect ekos_api_storage >/dev/null 2>&1; then
  REPORTS_ARCHIVE="${TARGET_DIR}/reports-${TIMESTAMP}.tar.gz"
  REPORT_COUNT="$(docker run --rm -v ekos_api_storage:/s:ro alpine:3.20 \
    sh -c 'find /s -type f 2>/dev/null | wc -l' | tr -d ' ' || echo 0)"

  if [[ "${REPORT_COUNT:-0}" -gt 0 ]]; then
    blog "archiving ${REPORT_COUNT} generated report file(s)"
    if docker run --rm -v ekos_api_storage:/s:ro alpine:3.20 \
      tar -czf - -C /s . >"$REPORTS_ARCHIVE" 2>/dev/null; then
      write_checksum "$REPORTS_ARCHIVE"
      FINAL_REPORTS="$(maybe_encrypt "$REPORTS_ARCHIVE")"
      [[ "$FINAL_REPORTS" == "$REPORTS_ARCHIVE" ]] || write_checksum "$FINAL_REPORTS"
      manifest_add "$TARGET_DIR" "reports" "$FINAL_REPORTS" "ok" "files=${REPORT_COUNT}"
      bok "reports archived: $(human_size "$(file_size "$FINAL_REPORTS")")"
    else
      rm -f "$REPORTS_ARCHIVE"
      bwarn "report archive failed (non-fatal)"
    fi
  else
    blog "no generated reports to archive"
  fi
fi

# ---------------------------------------------------------------------------
# 4. Workflow definitions as JSON
#
# Secondary, human-readable copy. The Postgres dump is the authoritative source;
# this exists so a single workflow can be inspected or re-imported without
# restoring a database.
# ---------------------------------------------------------------------------
if bcompose ps --services --filter status=running 2>/dev/null | grep -qx postgres; then
  WORKFLOW_FILE="${TARGET_DIR}/workflow-definitions-${TIMESTAMP}.json"
  blog "exporting workflow definitions"

  # `-tAc` gives a bare value with no headers or padding, and json_agg builds the
  # array server-side so no client-side JSON assembly is needed.
  if bcompose exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -tAc "
    SELECT COALESCE(json_agg(row_to_json(t))::text, '[]')
    FROM (
      SELECT w.id, w.name, w.description, w.status, w.\"organizationId\",
             w.\"createdAt\", w.\"updatedAt\",
             v.version, v.definition
      FROM workflows w
      LEFT JOIN workflow_versions v ON v.\"workflowId\" = w.id
      ORDER BY w.\"createdAt\"
    ) t" >"$WORKFLOW_FILE" 2>/dev/null && [[ -s "$WORKFLOW_FILE" ]]; then
    gzip -f "$WORKFLOW_FILE"
    WORKFLOW_FILE="${WORKFLOW_FILE}.gz"
    write_checksum "$WORKFLOW_FILE"
    manifest_add "$TARGET_DIR" "workflow-definitions" "$WORKFLOW_FILE" "ok" \
      "secondary human-readable copy; authoritative source is the postgres dump"
    bok "workflow definitions exported"
  else
    rm -f "$WORKFLOW_FILE"
    bwarn "workflow export failed (non-fatal; the postgres dump is authoritative)"
  fi
fi

# ---------------------------------------------------------------------------
# 5. Deployed image digests
#
# Records exactly which image bytes were running. A tag can be reassigned; a
# digest cannot, so this is what makes a restore reproducible rather than
# approximate.
# ---------------------------------------------------------------------------
IMAGES_FILE="${TARGET_DIR}/deployed-images-${TIMESTAMP}.txt"
{
  echo "# Images running at ${TIMESTAMP}"
  echo "# Restore with: docker pull <repo>@<digest>"
  docker ps --filter 'label=logging=promtail' --format '{{.Names}}\t{{.Image}}' 2>/dev/null | while IFS=$'\t' read -r name image; do
    digest="$(docker inspect --format '{{index .RepoDigests 0}}' "$name" 2>/dev/null || echo 'no-digest(local build)')"
    printf '%s\t%s\t%s\n' "$name" "$image" "$digest"
  done
} >"$IMAGES_FILE"
write_checksum "$IMAGES_FILE"
manifest_add "$TARGET_DIR" "deployed-images" "$IMAGES_FILE" "ok" "container -> image -> digest map"

bok "configuration backup complete -> ${TARGET_DIR}"
