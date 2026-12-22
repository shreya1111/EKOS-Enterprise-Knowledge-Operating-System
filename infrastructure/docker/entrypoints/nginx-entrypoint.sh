#!/bin/sh
# =============================================================================
# EKOS edge NGINX - bootstrap hook
#
# Dropped into /docker-entrypoint.d/ so the official nginx entrypoint runs it
# BEFORE nginx starts (and before 20-envsubst-on-templates.sh, which is why the
# number prefix is 05 -- see the Dockerfile COPY).
#
# Purpose: nginx refuses to start if `ssl_certificate` points at a missing file,
# which creates a chicken-and-egg problem with ACME issuance - certbot needs the
# HTTP-01 challenge served by nginx, but nginx will not boot without a cert.
# This generates a throwaway self-signed pair so the first boot always succeeds;
# certbot then replaces it and reloads.
# =============================================================================
set -eu

log() { echo "[nginx-bootstrap] $*"; }

SSL_DIR="${SSL_DIR:-/etc/nginx/ssl}"
LIVE_DIR="${SSL_DIR}/live/ekos"
DHPARAM_FILE="${SSL_DIR}/dhparam.pem"
CERT_CN="${PRIMARY_DOMAIN:-localhost}"

mkdir -p "$LIVE_DIR" /var/www/certbot /var/cache/nginx/static /var/cache/nginx/api

# ---------------------------------------------------------------------------
# Self-signed placeholder certificate
# ---------------------------------------------------------------------------
if [ ! -s "${LIVE_DIR}/fullchain.pem" ] || [ ! -s "${LIVE_DIR}/privkey.pem" ]; then
  log "no certificate at ${LIVE_DIR}; generating a self-signed placeholder for CN=${CERT_CN}"
  log "WARNING: replace this with a CA-issued certificate before serving real traffic"

  openssl req -x509 -nodes -newkey rsa:2048 \
    -days "${SELF_SIGNED_DAYS:-30}" \
    -keyout "${LIVE_DIR}/privkey.pem" \
    -out "${LIVE_DIR}/fullchain.pem" \
    -subj "/CN=${CERT_CN}/O=EKOS/OU=Bootstrap" \
    -addext "subjectAltName=DNS:${CERT_CN},DNS:localhost,IP:127.0.0.1" \
    >/dev/null 2>&1

  # ssl_stapling_verify needs a trusted chain file. A self-signed cert is its
  # own chain; stapling simply finds no OCSP responder and logs a warning.
  cp "${LIVE_DIR}/fullchain.pem" "${LIVE_DIR}/chain.pem"

  chmod 600 "${LIVE_DIR}/privkey.pem"
else
  log "using existing certificate at ${LIVE_DIR}/fullchain.pem"
  [ -s "${LIVE_DIR}/chain.pem" ] || cp "${LIVE_DIR}/fullchain.pem" "${LIVE_DIR}/chain.pem"
fi

# ---------------------------------------------------------------------------
# DH parameters for the DHE cipher suites in snippets/ssl.conf
#
# 2048-bit generation takes a few seconds; 4096 can take minutes, so bake a
# pre-generated file into the ssl volume if you want a larger group.
# ---------------------------------------------------------------------------
if [ ! -s "$DHPARAM_FILE" ]; then
  log "generating ${DHPARAM_BITS:-2048}-bit DH parameters (one-time, persisted to the ssl volume)"
  openssl dhparam -out "$DHPARAM_FILE" "${DHPARAM_BITS:-2048}" >/dev/null 2>&1
  log "DH parameters written to ${DHPARAM_FILE}"
fi

log "bootstrap complete"
