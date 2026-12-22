#!/usr/bin/env bash
# =============================================================================
# EKOS - configuration restore (Phase 6)
#
# Usage:
#   ./infrastructure/backup/restore-config.sh --file <archive> --to /tmp/ekos-restore
#   ./infrastructure/backup/restore-config.sh --latest --to /tmp/ekos-restore
#   ./infrastructure/backup/restore-config.sh --latest --list
#   ./infrastructure/backup/restore-config.sh --latest --tls-only
#
# DELIBERATE DESIGN: this NEVER overwrites the working tree in place.
#
# Extraction always goes to a staging directory (--to) and the operator copies
# what they need. Unpacking a config archive over a live checkout would silently
# revert local fixes, resurrect deleted files, and - if the archive was made with
# --include-secrets - overwrite .env.production with older credentials that no
# longer match the running databases. The staging step makes every one of those a
# visible, reviewable diff instead.
#
# --tls-only is the exception worth automating: restoring certificates into the
# nginx_ssl volume is a well-defined, low-risk operation during a host rebuild.
# =============================================================================
set -euo pipefail

# shellcheck source=./backup-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/backup-common.sh"

ARCHIVE=""
USE_LATEST=false
STAGING=""
LIST_ONLY=false
TLS_ONLY=false
FORCE=false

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
    --to)
      STAGING="${2:?}"
      shift 2
      ;;
    --list)
      LIST_ONLY=true
      shift
      ;;
    --tls-only)
      TLS_ONLY=true
      shift
      ;;
    --force)
      FORCE=true
      shift
      ;;
    -h | --help)
      sed -n '2,22p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) bdie "unknown argument: $1" ;;
  esac
done

# ---------------------------------------------------------------------------
# TLS-only path: restore certificates into the nginx_ssl volume
# ---------------------------------------------------------------------------
if [[ "$TLS_ONLY" == true ]]; then
  TLS_ARCHIVE="$ARCHIVE"
  if [[ "$USE_LATEST" == true || -z "$TLS_ARCHIVE" ]]; then
    TLS_ARCHIVE="$(find "$BACKUP_ROOT" -name 'tls-*.tar.gz*' ! -name '*.sha256' -type f \
      -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n1 | cut -d' ' -f2- || true)"
  fi
  [[ -n "$TLS_ARCHIVE" && -f "$TLS_ARCHIVE" ]] || bdie "no TLS archive found"

  blog "TLS archive: ${TLS_ARCHIVE}"
  [[ -f "${TLS_ARCHIVE}.sha256" ]] && { verify_checksum "$TLS_ARCHIVE" || bdie "CHECKSUM MISMATCH"; }

  WORK="$(mktemp -d)"
  trap 'rm -rf "$WORK"' EXIT
  SRC="$TLS_ARCHIVE"
  case "$SRC" in
    *.age)
      age -d -i "${AGE_IDENTITY_FILE:-$HOME/.age/key.txt}" -o "${WORK}/tls.tar.gz" "$SRC"
      SRC="${WORK}/tls.tar.gz"
      ;;
    *.gpg)
      gpg --batch --yes -o "${WORK}/tls.tar.gz" -d "$SRC"
      SRC="${WORK}/tls.tar.gz"
      ;;
  esac

  if [[ "$FORCE" != true ]]; then
    printf "\n${_YELLOW}This overwrites the certificates on the ekos_nginx_ssl volume.${_NC}\n"
    printf "Continue? [y/N] "
    read -r a
    [[ "$a" =~ ^[Yy]$ ]] || bdie "aborted"
  fi

  docker volume inspect ekos_nginx_ssl >/dev/null 2>&1 ||
    docker volume create ekos_nginx_ssl >/dev/null

  docker run --rm -i -v ekos_nginx_ssl:/ssl alpine:3.20 tar -xzf - -C /ssl <"$SRC" ||
    bdie "TLS restore FAILED"

  # Private keys must not be world-readable, and nginx refuses to start if it
  # considers the permissions unsafe.
  docker run --rm -v ekos_nginx_ssl:/ssl alpine:3.20 \
    sh -c 'find /ssl -name "privkey.pem" -exec chmod 600 {} \; 2>/dev/null || true'

  bok "TLS material restored"
  blog "reloading nginx"
  bcompose exec -T nginx nginx -s reload >/dev/null 2>&1 && bok "nginx reloaded" ||
    bwarn "nginx reload failed - restart it manually: docker compose -f ${BACKUP_COMPOSE_FILE} restart nginx"
  exit 0
fi

# ---------------------------------------------------------------------------
# Config archive path
# ---------------------------------------------------------------------------
if [[ "$USE_LATEST" == true ]]; then
  ARCHIVE="$(find "$BACKUP_ROOT" -name 'config-*.tar.gz*' ! -name '*.sha256' -type f \
    -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n1 | cut -d' ' -f2- || true)"
  [[ -n "$ARCHIVE" ]] || bdie "no configuration archive found under ${BACKUP_ROOT}"
fi

[[ -n "$ARCHIVE" ]] || bdie "specify --file <archive> or --latest"
[[ -f "$ARCHIVE" ]] || bdie "file not found: ${ARCHIVE}"

blog "archive: ${ARCHIVE}"
[[ -f "${ARCHIVE}.sha256" ]] && { verify_checksum "$ARCHIVE" && bok "checksum ok" || bdie "CHECKSUM MISMATCH"; }

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

SOURCE="$ARCHIVE"
case "$SOURCE" in
  *.age)
    command -v age >/dev/null || bdie "'age' is required to decrypt this archive"
    age -d -i "${AGE_IDENTITY_FILE:-$HOME/.age/key.txt}" -o "${WORK_DIR}/config.tar.gz" "$SOURCE"
    SOURCE="${WORK_DIR}/config.tar.gz"
    ;;
  *.gpg)
    command -v gpg >/dev/null || bdie "'gpg' is required to decrypt this archive"
    gpg --batch --yes -o "${WORK_DIR}/config.tar.gz" -d "$SOURCE"
    SOURCE="${WORK_DIR}/config.tar.gz"
    ;;
esac

if [[ "$LIST_ONLY" == true ]]; then
  blog "archive contents:"
  tar -tzf "$SOURCE" | sed 's/^/    /'
  exit 0
fi

[[ -n "$STAGING" ]] || bdie "--to <directory> is required (this script never overwrites the working tree)"

mkdir -p "$STAGING"
chmod 700 "$STAGING"

blog "extracting to ${STAGING}"
tar -xzf "$SOURCE" -C "$STAGING" || bdie "extraction FAILED"
bok "extracted"

# ---------------------------------------------------------------------------
# Warn about anything sensitive that landed in the staging directory
# ---------------------------------------------------------------------------
if [[ -f "${STAGING}/.env.production" ]]; then
  chmod 600 "${STAGING}/.env.production"
  bwarn "the archive contained .env.production (mode set to 600)"
  bwarn "Do NOT copy it over a live .env.production without checking: if the database"
  bwarn "passwords have been rotated since the backup, the app will fail to connect."
fi

# ---------------------------------------------------------------------------
# Show the operator exactly what differs from the current checkout
# ---------------------------------------------------------------------------
printf "\n${_CYAN}Differences vs the current working tree:${_NC}\n"
DIFF_COUNT=0
while IFS= read -r -d '' staged; do
  rel="${staged#"$STAGING"/}"
  current="${BACKUP_REPO_ROOT}/${rel}"
  if [[ ! -f "$current" ]]; then
    printf "  ${_YELLOW}only in backup:${_NC} %s\n" "$rel"
    DIFF_COUNT=$((DIFF_COUNT + 1))
  elif ! cmp -s "$staged" "$current"; then
    printf "  ${_YELLOW}differs:${_NC}        %s\n" "$rel"
    DIFF_COUNT=$((DIFF_COUNT + 1))
  fi
done < <(find "$STAGING" -type f -print0)

if [[ "$DIFF_COUNT" -eq 0 ]]; then
  bok "the backed-up configuration is identical to the current working tree"
else
  printf "\n  %d file(s) differ.\n" "$DIFF_COUNT"
fi

printf "\n${_GREEN}Configuration staged at %s${_NC}\n" "$STAGING"
printf "Review, then copy only what you need. For example:\n"
printf "  diff -u %s/docker-compose.prod.yml %s/docker-compose.prod.yml\n" "$BACKUP_REPO_ROOT" "$STAGING"
printf "  cp -i %s/infrastructure/nginx/... %s/infrastructure/nginx/...\n" "$STAGING" "$BACKUP_REPO_ROOT"
printf "\nRemove the staging directory when finished: rm -rf %s\n" "$STAGING"
