# EKOS Deployment Guide

End-to-end instructions for deploying the Enterprise Knowledge Operating System
to production on Docker Compose.

- [1. Prerequisites](#1-prerequisites)
- [2. First-time setup](#2-first-time-setup)
- [3. TLS certificates](#3-tls-certificates)
- [4. Deploying](#4-deploying)
- [5. The monitoring stack](#5-the-monitoring-stack)
- [6. Verifying a deployment](#6-verifying-a-deployment)
- [7. Scaling](#7-scaling)
- [8. Secrets management](#8-secrets-management)
- [9. Backups](#9-backups)
- [10. Upgrading and rolling back](#10-upgrading-and-rolling-back)
- [11. Migration safety](#11-migration-safety)

---

## 1. Prerequisites

### Host sizing

| Component | Minimum | Recommended | Why |
| --- | --- | --- | --- |
| CPU | 8 cores | 16 cores | Embedding generation and PDF/Excel rendering are CPU-bound |
| RAM | 16 GB | 32 GB | The sentence-transformers model holds ~1.5 GB resident *per AI replica*; Postgres, Neo4j and Redis add ~7 GB of limits |
| Disk | 100 GB SSD | 500 GB NVMe | Documents, ChromaDB indexes, Postgres WAL, Loki chunks and Prometheus TSDB all grow continuously |
| OS | Any Linux with kernel 5.x | Ubuntu 22.04 / Debian 12 | cgroup v2 for accurate container metrics |

Add the totals in `.env.production.example` before sizing: the default limits
request roughly 24 GB across all services.

### Software

```bash
docker --version          # >= 24.0
docker compose version    # >= 2.20 (the v2 plugin, not docker-compose v1)
git --version
openssl version           # for generate-secrets.sh
envsubst --version        # gettext / gettext-base, for render-monitoring-config.sh
```

### DNS and network

- An `A`/`AAAA` record for `PRIMARY_DOMAIN` pointing at the host.
- Inbound `80` and `443` open. **Nothing else.** Postgres, Redis and Neo4j
  publish no host ports in production, and the observability UIs bind to
  loopback.
- Outbound `443` to `api.sambanova.ai` (LLM), your SMTP host, and your container
  registry.

---

## 2. First-time setup

```bash
sudo mkdir -p /opt/ekos && sudo chown "$USER" /opt/ekos
git clone <your-repo-url> /opt/ekos
cd /opt/ekos

# 1. Generate all cryptographic secrets into .env.production
./infrastructure/scripts/generate-secrets.sh

# 2. Fill in the values that cannot be generated
$EDITOR .env.production
```

`generate-secrets.sh` creates `.env.production` from the example, generates every
password and signing key with `openssl rand`, and lists whatever placeholders
remain. You must supply by hand:

| Variable | Notes |
| --- | --- |
| `PRIMARY_DOMAIN` | Public hostname; used for TLS, CORS and the CSP |
| `SAMBANOVA_API_KEY` | The platform's only LLM credential |
| `CORS_ORIGIN` | Exact public origin(s), scheme included, comma-separated |
| `REGISTRY` | Container registry, e.g. `ghcr.io/your-org` |
| `SMTP_*`, `SLACK_WEBHOOK_URL` | Notification delivery (Phase 5) |
| `ALERT_EMAIL_*`, `PAGER_WEBHOOK_URL` | Alert routing |
| `TRUSTED_PROXY_CIDR` | Your load balancer / CDN egress range, if any |
| `METRICS_ALLOW_CIDR` | Operator CIDR permitted to reach `/metrics` |
| `BACKUP_S3_BUCKET` | Off-host backup target — see [§9](#9-backups) |

The file is created `0600`. Keep it that way; `deploy.sh` warns if it is not.

### Create the least-privilege monitoring role

`postgres-exporter` and Grafana's Postgres datasource should not use the
application's superuser:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production \
  exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
CREATE ROLE ekos_monitor LOGIN PASSWORD 'value-of-POSTGRES_EXPORTER_PASSWORD';
GRANT pg_monitor TO ekos_monitor;
GRANT CONNECT ON DATABASE ekos TO ekos_monitor;
SQL
```

`pg_monitor` grants read access to the statistics views and nothing else — no
table data.

---

## 3. TLS certificates

The edge container generates a **self-signed placeholder** on first boot so
NGINX can start before a real certificate exists. This resolves the
chicken-and-egg problem: certbot's HTTP-01 challenge needs NGINX running, but
NGINX will not start if `ssl_certificate` points at a missing file.

Replace it with a real certificate:

```bash
# Start the edge so it can serve the ACME challenge
docker compose -f docker-compose.prod.yml --env-file .env.production up -d nginx

# Issue the certificate
docker compose -f docker-compose.prod.yml --env-file .env.production \
  run --rm certbot certonly \
    --webroot --webroot-path=/var/www/certbot \
    -d "$PRIMARY_DOMAIN" \
    --email "$CERTBOT_EMAIL" --agree-tos --no-eff-email

# NGINX reads from a fixed path, so link the issued cert into place
docker compose -f docker-compose.prod.yml --env-file .env.production \
  exec nginx sh -c '
    mkdir -p /etc/nginx/ssl/live/ekos
    cp -L /etc/nginx/ssl/live/'"$PRIMARY_DOMAIN"'/fullchain.pem /etc/nginx/ssl/live/ekos/fullchain.pem
    cp -L /etc/nginx/ssl/live/'"$PRIMARY_DOMAIN"'/privkey.pem  /etc/nginx/ssl/live/ekos/privkey.pem
    cp -L /etc/nginx/ssl/live/'"$PRIMARY_DOMAIN"'/chain.pem    /etc/nginx/ssl/live/ekos/chain.pem
    nginx -s reload'

# Enable automatic renewal (checks twice daily, acts inside the last 30 days)
docker compose -f docker-compose.prod.yml --env-file .env.production \
  --profile tls up -d certbot
```

The indirection through `live/ekos/` means the NGINX config never contains a
hostname, so the same image works for any domain.

**Behind a cloud load balancer that terminates TLS instead:** delete the
`include /etc/nginx/snippets/ssl.conf;` line from the 443 server block and set
`TRUSTED_PROXY_CIDR` to the load balancer's range. Keep the HSTS header.

Expiry is monitored by the blackbox `tls_connect` probe and alerts at 14 days
(warning) and 3 days (critical).

---

## 4. Deploying

```bash
./infrastructure/scripts/deploy.sh --build      # first deploy: build locally
./infrastructure/scripts/deploy.sh              # later: pull the current git SHA
./infrastructure/scripts/deploy.sh --tag v1.4.2 # a specific release
./infrastructure/scripts/deploy.sh --dry-run    # validate configuration only
```

`deploy.sh` runs:

1. **Preflight** — Docker reachable, no `CHANGE_ME` values, required variables
   set, `JWT_SECRET != JWT_REFRESH_SECRET`, ≥10 GB free disk.
2. **Backup** — full backup before any schema change. Aborts the deploy if the
   backup fails, because forward-only migrations have no other way back.
3. **Pull/build** images at the resolved tag.
4. **Validate** — `compose config`, monitoring config render, `nginx -t`.
5. **Migrate** — `prisma migrate deploy` then `alembic upgrade head`, both in
   one-off containers so a failure aborts while the **old** stack still serves.
6. **Rolling restart** — backend first, then the edge, waiting on healthchecks.
7. **Health check** — automatic rollback to the previous tag on failure.
8. **Record** the release in `infrastructure/scripts/.releases`.

---

## 5. The monitoring stack

```bash
# One-time: render the Alertmanager config and its secret files
./infrastructure/scripts/render-monitoring-config.sh

docker compose -f docker-compose.monitoring.yml --env-file .env.production up -d
```

The monitoring stack joins the application's `ekos-net` network as an external
network, so Prometheus scrapes service names directly. **Start the application
stack first**, or the network will not exist.

All UIs bind to `127.0.0.1`. Reach them over an SSH tunnel:

```bash
ssh -L 3001:127.0.0.1:3001 -L 9090:127.0.0.1:9090 -L 9093:127.0.0.1:9093 user@host
# Grafana http://localhost:3001 · Prometheus :9090 · Alertmanager :9093
```

Dashboards are provisioned read-only from
`infrastructure/monitoring/grafana/dashboards/`. Edit the JSON and redeploy
rather than editing in the UI, where changes are reverted on the next reload.

---

## 6. Verifying a deployment

```bash
./infrastructure/scripts/health-check.sh
BASE_URL="https://$PRIMARY_DOMAIN" ./infrastructure/scripts/health-check.sh
./infrastructure/scripts/health-check.sh --wait 300   # block until healthy
```

Checks container state and restart loops, all liveness/readiness/queue probes,
Postgres migration state (**including that the 13 Alembic-managed `ai_*` tables
still exist**), Redis, Neo4j, both `/metrics` endpoints, that exactly one cron
scheduler leader exists, and — with `BASE_URL` — that `/metrics` is *not*
publicly reachable and HTTP redirects to HTTPS.

### Probe semantics

| Endpoint | Meaning |
| --- | --- |
| `/health` | Pre-existing compatibility endpoint |
| `/health/live` | Process-local only. Never touches the network — a liveness probe that checks Postgres turns a database failover into a fleet-wide restart storm |
| `/health/ready` | 503 while Postgres or Redis is unreachable. `degraded` (200) when only background processing is impaired |
| `/health/queue` | Queue health, separate so a backlog never evicts HTTP replicas from the load balancer |

---

## 7. Scaling

Edit `.env.production` and redeploy:

```bash
API_REPLICAS=4
WORKER_REPLICAS=4
AI_REPLICAS=1        # see the constraint below
```

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d \
  --scale api=4 --scale api-worker=4
```

### What scales cleanly

- **`api`** — stateless. Workers and the scheduler are disabled on API replicas
  (`WORKERS_ENABLED=false`, `SCHEDULER_ENABLED=false`), so scaling the API does
  not multiply job concurrency.
- **`api-worker`** — every replica competes for a Redis lease and exactly one
  wins the cron scheduler. Verified with three replicas: `sum(ekos_scheduler_leader) == 1`,
  and after killing the leader another acquired the lease within one TTL.

### Constraints

| Constraint | Detail |
| --- | --- |
| **`AI_REPLICAS` must stay at 1** | ChromaDB runs embedded; a persistent index cannot be shared safely between processes. Switch to the `chroma-server` profile before scaling |
| **Postgres connections** | `(API_REPLICAS + WORKER_REPLICAS) × DB_POOL_SIZE` plus the Python pools must stay well under `max_connections` (200) |
| **Memory per AI replica** | ~1.5 GB for the embedding model alone, before request working set |
| **`TRUST_PROXY_HOPS`** | Must be ≥1 behind the edge, or `express-rate-limit` buckets the whole fleet under the proxy's IP |

---

## 8. Secrets management

The default is a `0600` `.env.production` on the host. For anything with a
compliance requirement, inject secrets at runtime instead:

**AWS Secrets Manager**

```bash
# Fetch into the process environment at deploy time; never write to disk
aws secretsmanager get-secret-value --secret-id ekos/production \
  --query SecretString --output text \
| jq -r 'to_entries[] | "\(.key)=\(.value)"' > /dev/shm/ekos.env
chmod 600 /dev/shm/ekos.env
ENV_FILE=/dev/shm/ekos.env ./infrastructure/scripts/deploy.sh
shred -u /dev/shm/ekos.env
```

**Docker secrets / Vault** — every service reads its configuration from the
environment, so any injector that populates the environment works without code
changes.

### Rotation

```bash
./infrastructure/scripts/generate-secrets.sh --force
```

Read the warnings it prints. In particular:

- Rotating `POSTGRES_PASSWORD` requires `ALTER USER` in the database **first**,
  or the application cannot connect.
- Rotating `JWT_SECRET` invalidates every issued token and logs out all users.
- `SAMBANOVA_API_KEY` rotates independently at the provider.

---

## 9. Backups

```bash
crontab infrastructure/backup/crontab   # edit EKOS_HOME first
```

| Schedule | What |
| --- | --- |
| Daily 02:15 UTC | Full backup with `--quiesce` (consistent vector store) |
| Daily 14:15 UTC | Postgres only — halves worst-case data loss to ~12 h |
| Sundays 04:00 UTC | **Restore drill** into a throwaway database |
| Mondays 03:00 UTC | Docker image/build-cache prune |

Tiering is grandfather-father-son and derived from the date, so one nightly job
produces daily, weekly and monthly retention without dumping three times.

**Set `BACKUP_S3_BUCKET`.** Without it, backups live only on the host that holds
the data they protect. Also set `BACKUP_ENCRYPTION_RECIPIENT` (age or GPG):
backups contain full document text and bcrypt password hashes.

The weekly restore drill is the most valuable line in the crontab. An untested
backup is a hypothesis.

---

## 10. Upgrading and rolling back

```bash
./infrastructure/scripts/rollback.sh --list             # release history
./infrastructure/scripts/rollback.sh                    # previous release
./infrastructure/scripts/rollback.sh --tag v1.4.1
./infrastructure/scripts/rollback.sh --with-database    # DESTRUCTIVE
```

Rolling back **code** is safe. Rolling back the **database** is not, and the two
are not symmetric — see [§11](#11-migration-safety). The default is code-only;
the script inspects recently applied migrations and warns before proceeding.

---

## 11. Migration safety

This database is co-owned by two migration tools:

| Tool | Owns |
| --- | --- |
| **Prisma** | Phase 1/2/5 tables — users, organizations, documents, workflows, executions, approvals, notifications, reports, audit |
| **Alembic** | Phase 3/4 tables — the 13 `ai_*` tables for chat, RAG and the agent system |

### Never run `prisma migrate dev` against a deployed database

`migrate dev`'s drift detection sees the Alembic-managed tables as unexpected and
offers only to reset the entire `public` schema. Its generated diff literally
contains `DROP TABLE` for all 13 `ai_*` tables.

Enforced in three places:

- container entrypoints run `prisma migrate deploy` only
- `deploy.sh` runs `migrate deploy` in a one-off container
- CI uses `migrate deploy`, so the habit never forms

`health-check.sh` asserts ≥13 `ai_*` tables exist after every deploy, and
`backup-postgres.sh` verifies they are present inside each dump.

### Writing migrations

Prefer **additive** changes: new nullable columns, new tables, new indexes. They
keep a code-only rollback safe, because the previous release runs fine against a
slightly newer schema. A `NOT NULL` column without a default, a dropped or
renamed column, or a tightened constraint makes rollback unsafe — the old code
fails on write. If one is unavoidable, split it across two releases: add
nullable and backfill first, tighten in the next.

---

## Related documents

- [Production README](../PRODUCTION_README.md) — quick reference
- [Architecture](./ARCHITECTURE_PRODUCTION.md) — deployment and monitoring topology
- [Runbook](./RUNBOOK.md) — alert-by-alert response procedures
- [Disaster Recovery](./DISASTER_RECOVERY.md) — RTO/RPO and recovery scenarios
- [Troubleshooting](./TROUBLESHOOTING.md) — symptom-driven diagnosis
