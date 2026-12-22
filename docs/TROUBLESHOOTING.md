# EKOS Troubleshooting Guide

Symptom-driven diagnosis for problems that have no alert attached. For alert
response, use the [Runbook](./RUNBOOK.md).

```bash
cd /opt/ekos
C="docker compose -f docker-compose.prod.yml --env-file .env.production"
M="docker compose -f docker-compose.monitoring.yml --env-file .env.production"
```

---

## Deployment and startup

### `deploy.sh` aborts in preflight

| Message | Cause and fix |
| --- | --- |
| `Unset REQUIRED values` | `CHANGE_ME` placeholders remain. The script lists them; supply real values |
| `JWT_SECRET and JWT_REFRESH_SECRET are identical` | A refresh token would be accepted as an access token. `generate-secrets.sh --force` |
| `only NGB free on /` | Needs ≥10 GB: a deploy holds both old and new image sets. `docker image prune -af` |
| `.env.production has mode 644` | `chmod 600 .env.production` |
| `docker compose v2 plugin not found` | Install the plugin; `docker-compose` v1 is not supported |

### Container exits immediately

```bash
$C logs --tail 100 <service>
docker inspect --format '{{.State.ExitCode}} {{.State.OOMKilled}}' <container>
```

| Exit code | Meaning |
| --- | --- |
| 1 | Application error — the logs name it |
| 137 | SIGKILL, almost always OOM. Raise the `*_MEMORY_LIMIT` |
| 143 | SIGTERM — an orderly stop, not a crash |
| 126/127 | Entrypoint not executable / not found |

### `EACCES: permission denied, mkdir 'logs'`

The API's winston config uses the **relative** path `logs/error.log`, and the CMD
runs from `/app` — so it needs `/app/logs` to be writable by uid 1001, not
`/app/apps/api/logs`. The production Dockerfile creates and chowns `/app/logs`
for this reason. If you see this after editing the Dockerfile, that directory was
lost.

### `MODULE_NOT_FOUND` at startup

```bash
docker run --rm --entrypoint sh ekos-api:<tag> -c 'ls node_modules | wc -l; ls apps/api/node_modules'
```

Two distinct causes, both specific to npm workspaces:

1. **A nested workspace dependency was not copied.** npm does not hoist
   everything: when two workspaces request incompatible ranges, the loser is
   installed under `apps/api/node_modules`. This lockfile pins `axios@1.7.9`
   there. The runtime stage must copy **both** `/app/node_modules` and
   `/app/apps/api/node_modules`.
2. **An incomplete manifest set changed hoisting.** The `prod-deps` stage must
   copy *every* workspace `package.json`, exactly like the `deps` stage. With a
   subset, npm resolves a different layout and packages go missing.

### `PrismaClientInitializationError: could not locate the Query Engine`

```
generated for "linux-musl", but the deployment required "linux-musl-openssl-3.0.x"
```

`prisma generate` picks its engine by probing the local platform. The **build**
stage must have `openssl` installed so it resolves the same target as the runtime
stage. Adding `binaryTargets` to `schema.prisma` also works but puts a
deployment detail into the application schema.

### `bcrypt` fails to load

The `prod-deps` stage must **not** use `--ignore-scripts` — install scripts are
what compile bcrypt's native binding, and there is no prebuilt musl binary. That
stage also needs `python3 make g++ libc-dev`.

### NGINX will not start: `host not found in upstream "api:4000"`

NGINX resolves every `upstream server` hostname **at startup** and aborts if one
fails. Either the upstream container is not running, or it is not on `ekos-net`.
`deploy.sh` starts backend services before the edge for this reason.

To validate the config without the upstreams present:

```bash
docker run --rm --entrypoint /bin/sh \
  -e PRIMARY_DOMAIN=test.local -e API_UPSTREAM=127.0.0.1:4000 \
  -e AI_UPSTREAM=127.0.0.1:8000 -e WEB_UPSTREAM=127.0.0.1:8080 \
  -e GRAFANA_UPSTREAM=127.0.0.1:3000 \
  ekos-nginx:<tag> -c '/docker-entrypoint.sh nginx -t'
```

### NGINX: `"<directive>" directive is duplicate`

nginx treats a repeated directive at the same level as an **error, not an
override**. This bites when a snippet and a location both set the same thing.
Two are already handled deliberately:

- `proxy_buffering` is not declared in `proxy-params.conf` (it is the default
  anyway), so streaming locations can set `off`.
- `Connection`/`proxy_http_version` are set **only** in `proxy-params.conf`,
  using the `$connection_upgrade` map so no location needs an override.

### NGINX: literal `${VARIABLE}` in the config

The official entrypoint's `envsubst` only substitutes variables that exist in the
environment; an undefined one is left as the literal string and nginx fails to
parse. Every templated variable has a default `ENV` in
`Dockerfile.nginx.prod` — add one there for any new variable.

### `ssl_stapling ignored, no OCSP responder URL`

Expected with the self-signed bootstrap certificate — it has no OCSP responder.
The warning disappears once a CA-issued certificate is installed.

---

## Compose configuration

### `can't set container_name and <service> as container name must be unique`

`container_name` is mutually exclusive with `deploy.replicas > 1`. The replicated
services (`api`, `api-worker`, `ai`, `ai-worker`) deliberately omit it; Compose
names them `ekos-api-1`, `ekos-api-2`, etc. Promtail keys off the
`logging_service` label rather than the container name so log labels stay stable
across replica indexes.

### Monitoring stack cannot reach the application

```bash
docker network inspect ekos-net --format '{{range .Containers}}{{.Name}} {{end}}'
```

`ekos-net` is created by `docker-compose.prod.yml` and declared `external` in the
monitoring file. **Start the application stack first**, or the network does not
exist. If containers are on separate networks, they cannot resolve each other's
service names.

### Alertmanager will not start

It mounts `infrastructure/monitoring/generated/alertmanager.yml`, which does not
exist until you render it:

```bash
./infrastructure/scripts/render-monitoring-config.sh
```

Alertmanager does not expand environment variables in its own config, which is
why it is templated while Loki/Promtail (`-config.expand-env`) and the OTel
collector (`${env:VAR}`) are not.

---

## Runtime behaviour

### Requests get 429 that should not

```logql
{service="ekos-nginx"} | json | status = "429" | line_format "{{.remote_addr}} {{.uri}}"
```

If **every** client shows the same `remote_addr`, real-IP recovery is
misconfigured: add your load balancer's range to `TRUSTED_PROXY_CIDR`, and make
sure `TRUST_PROXY_HOPS` ≥ 1 so `express-rate-limit` also sees real client IPs.
Otherwise the whole fleet shares one rate-limit bucket.

Auth endpoints are intentionally strict at 5 r/m. Load tests will hit this — that
is the limiter working, not a fault.

### SSE / streaming chat delivers everything at the end

Buffering is enabled somewhere in the chain. The location for streaming chat sets
`proxy_buffering off`, `gzip off` and `X-Accel-Buffering: no` for exactly this
reason — gzip buffers too, which stalls a stream just as effectively.

Check the request path actually matches the regex
`^/api/v1/chat/.*(stream|sse)`. A client calling a different path falls through
to the generic `/api/v1/` location, which buffers.

### Uploads fail with 413

`NGINX_CLIENT_MAX_BODY_SIZE` / `MAX_UPLOAD_SIZE` at the edge must be ≥ the app's
own body limit (10 MB in `apps/api/src/server.ts`). The edge rejects first, so a
mismatch shows as a 413 with nothing in the application logs.

### CORS errors in the browser

`CORS_ORIGIN` must be the **exact** public origin including scheme, and must not
have a trailing slash. Multiple origins are comma-separated. Note the browser
also enforces the CSP `connect-src` directive — for a cross-origin API, add the
origin to `CSP_CONNECT_EXTRA` as well, or the request is blocked before CORS is
even evaluated.

### Scheduled workflows fire multiple times

This was the Phase 5 blocker and is fixed by the Redis lease. If it recurs:

```bash
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" -n 3 GET ekos:scheduler:leader'
```

Then `sum(ekos_scheduler_leader)` must equal 1. Causes of >1: replicas pointed at
**different Redis instances** (each grants its own lease), or a differing
`SCHEDULER_LEASE_KEY`. See [Runbook](./RUNBOOK.md#scheduler-leader).

### Reports generate but cannot be downloaded

`api` and `api-worker` must share the `api_storage` volume — the worker writes
the file and the API serves it. If only one has the mount, generation succeeds and
download 404s.

---

## Observability

### A target shows as DOWN in Prometheus but the service is healthy

```bash
$C exec prometheus wget -qO- http://api:4000/metrics | head -3   # from Prometheus's namespace
```

- `dns_sd_configs` discovers replicas by service name; the container must be on
  `ekos-net`.
- The `ekos-ai` job uses a 30 s interval with a 20 s timeout because AI endpoints
  are slow. Prometheus **rejects a timeout longer than the interval**, so if you
  raise one, raise both.

### `/metrics` returns 403 through the edge

Working as intended. It exposes route names, queue depths and error counts, which
is reconnaissance material. Add your operator CIDR to `METRICS_ALLOW_CIDR`, or
reach it over an SSH tunnel.

### Route labels are all `unmatched` or `other`

Not a bug, but worth understanding:

- `req.route` is unset whenever middleware short-circuits **before** routing —
  which includes every 401. Those paths are sanitised into a route-shaped
  template (`/api/workflows/:id`) rather than labelled verbatim.
- After 200 distinct sanitised labels, everything new collapses to `other`. That
  cap is deliberate: a scanner probing random URLs would otherwise mint one time
  series per URL and exhaust Prometheus's memory.

### Logs missing from Loki

```bash
$M logs promtail --tail 50
```

1. **No `logging=promtail` label** on the container — Promtail's Docker service
   discovery filters on it, so the container is never scraped.
2. **No `logging_service` label** — the relabel config drops entries with an
   empty `service` label rather than creating a junk stream.
3. **Probe traffic** is dropped on purpose (`/health`, `/metrics`, `/healthz`).
4. **Rate limited** — raise `LOKI_INGESTION_RATE_MB`.
5. **Out-of-order timestamps** — host clock skew; check NTP.

### Traces are empty with `OTEL_ENABLED=true`

The Node bootstrap must be **preloaded**, not imported:

```
NODE_OPTIONS="--require ./apps/api/dist/observability/tracing.js"
```

Auto-instrumentation patches modules as they are `require()`d. If express, pg or
ioredis are already in the require cache when the SDK starts, they are never
patched — which is exactly what importing it from the top of `index.ts` causes,
because the emitted CommonJS runs it after the other imports.

Also note tail sampling: healthy fast requests are sampled at 10%. Errors, slow
requests and agent/graph/chat/workflow routes are always kept, so look for a
trace you expect to be retained.

### Grafana dashboard edits disappear

`allowUiUpdates: false`. Dashboards are provisioned from disk and reloaded every
30 s. Edit the JSON in `infrastructure/monitoring/grafana/dashboards/` and
redeploy. Read-only is preferable to silently reverting an operator's change
during an incident.

### Queue depth looks multiplied by the replica count

Use `max by (queue)`, not `sum`. Every replica reads the same value from Redis, so
summing multiplies it. The recording rules already do this — build panels on
`ekos:queue_depth` rather than the raw gauge.

---

## Performance

### Everything is slow but CPU is low

Check `nodejs_eventloop_lag_p99_seconds` first. A blocked event loop adds latency
to every concurrent request on that replica while CPU looks unremarkable. Adding
replicas spreads it but does not fix it — see
[Runbook](./RUNBOOK.md#event-loop-lag).

### Latency has two distinct bands

Look at the latency **heatmap** rather than the percentile line. Two bands mean a
fast path and a slow path (cache hit vs miss, or cheap vs expensive query
plan) — percentiles average them into one misleading number.

### Search got slower with no code change

```promql
ekos_ai_pipeline_stage_duration_seconds   # which stage regressed?
neo4j_page_cache_hits_total               # graph no longer fits in cache?
```

As the corpus grows, the ChromaDB index and the graph eventually exceed their
caches. Raise `NEO4J_PAGECACHE` and check `ai_storage` volume I/O.

### Postgres queries degrade over weeks

The Phase 5 tables (`workflow_executions`, `notifications`, `audit_logs`) are
high-churn. `postgresql.conf` already lowers the autovacuum scale factors for
this, but verify it is keeping up:

```sql
SELECT relname, n_dead_tup, last_autovacuum FROM pg_stat_user_tables
ORDER BY n_dead_tup DESC LIMIT 10;
```

After a restore, always `ANALYZE` — freshly loaded tables have no planner
statistics, so the first queries pick bad plans and look pathologically slow.
`restore-postgres.sh` does this automatically.

### Memory grows steadily over days

Compare the first and last hour of a soak window:

| Metric | Growing means |
| --- | --- |
| `nodejs_heap_size_used_bytes` (rising floor between GCs) | Node leak |
| `process_resident_memory_bytes{service="ekos-ai"}` | PyMuPDF/torch growth — lower `CELERY_MAX_TASKS_PER_CHILD` |
| `process_open_fds` | File-descriptor leak |
| `pg_stat_activity_count` | Pooled connections not being released |
| `redis_memory_used_bytes` with flat key count | Fragmentation — `activedefrag` reclaims it |

---

## Backups

### `Backup ABORTED: the authoritative datastore could not be dumped`

Postgres failure is fatal by design — a "backup" without the authoritative data
is not a backup, and continuing would produce a directory that looks complete.
The incomplete directory is left in place for inspection.

### `dump is suspiciously small` / `pg_restore could not read the table of contents`

A truncated dump is worse than no dump, because it looks like success. Usual
cause is the disk filling mid-dump. Check free space at `BACKUP_ROOT`.

### `no ai_* table data in the dump`

Expected for `--schema-only`. Otherwise investigate immediately: it means the 13
Alembic-managed Phase 3/4 tables are missing from the database — the signature of
a `prisma migrate dev` having been run. Never run it against a deployed database.

### `CHECKSUM MISMATCH - refusing to restore`

Silent bit rot, or an interrupted transfer. Use an older tier (`weekly/`,
`monthly/`) and investigate the storage.

### Restore leaves the app unable to connect

`pg_dumpall --globals-only --no-role-passwords` is used so the dump is safe to
read, which means role passwords are **not** restored. Reset them from
`.env.production` after restoring — see
[DR §5](./DISASTER_RECOVERY.md#postgres-volume-lost-or-corrupt).

---

## Diagnostic one-liners

```bash
# What is actually running, and is it healthy?
$C ps --format 'table {{.Service}}\t{{.Status}}'

# Resource usage right now
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'

# Errors across every service in the last 15 minutes
$C logs --since 15m 2>&1 | grep -iE '\berror\b|exception|fatal' | tail -50

# Full readiness breakdown
$C exec api curl -s localhost:4000/health/ready | jq
$C exec ai  curl -s localhost:8000/health/ready | jq

# Queue state
$C exec api-worker curl -s localhost:4001/health/queue | jq

# Scheduler leaders (must total 1)
$C exec api-worker curl -s localhost:4001/metrics | grep '^ekos_scheduler_leader'

# Which Prometheus targets are down?
$M exec prometheus wget -qO- 'http://localhost:9090/api/v1/query?query=up==0' | jq '.data.result[].metric'

# Currently firing alerts
$M exec prometheus wget -qO- 'http://localhost:9090/api/v1/alerts' \
  | jq -r '.data.alerts[] | "\(.labels.severity)\t\(.labels.alertname)"'

# Postgres: connections, size, longest transaction
$C exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
  SELECT (SELECT count(*) FROM pg_stat_activity) AS conns,
         pg_size_pretty(pg_database_size(current_database())) AS size,
         (SELECT max(now()-xact_start) FROM pg_stat_activity WHERE state<>'idle') AS longest_tx;"

# Verify the Alembic-managed tables survive
$C exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "
  SELECT count(*) FROM information_schema.tables
  WHERE table_schema='public' AND table_name LIKE 'ai_%';"   # expect >= 13
```

---

## Related documents

- [Runbook](./RUNBOOK.md) — alert response
- [Deployment Guide](./DEPLOYMENT_GUIDE.md)
- [Disaster Recovery](./DISASTER_RECOVERY.md)
- [Architecture](./ARCHITECTURE_PRODUCTION.md)
- [Load Testing](../infrastructure/load-testing/README.md)
