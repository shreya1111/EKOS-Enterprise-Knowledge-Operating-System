# EKOS Runbook

Response procedures for every alert defined in
`infrastructure/monitoring/prometheus/rules/alert.rules.yml`. Each alert's
`runbook` annotation links to the anchor below.

## How to use this

1. **Read the alert body.** Every alert carries a summary, a description of what
   the condition means, and the affected instance/queue/container.
2. **Check for an inhibiting cause first.** Alertmanager suppresses downstream
   alerts, so if you were paged for `PostgresDown` the api/ai/queue alerts are
   *already* known consequences — fix the cause.
3. **Follow the section below.** Each has: what it means, immediate triage, and
   resolution.

### Standard commands

```bash
cd /opt/ekos
C="docker compose -f docker-compose.prod.yml --env-file .env.production"
M="docker compose -f docker-compose.monitoring.yml --env-file .env.production"

$C ps                                    # container state
$C logs --tail 200 -f <service>          # live logs
./infrastructure/scripts/health-check.sh # full verification
```

---

## Availability

### Target down
<a id="target-down"></a>

Prometheus cannot scrape a target for >2 min. The process is gone, or its metrics
endpoint is unreachable.

```bash
$C ps                      # is the container running?
$C logs --tail 100 <svc>   # why did it stop?
docker inspect --format '{{.RestartCount}} {{.State.Health.Status}}' <container>
```

- **Container exited** → read the last logs before exit. OOM shows as
  `State.OOMKilled: true`; see [container OOM](#container-oom).
- **Container healthy but unscraped** → check the Prometheus target list
  (`:9090/targets`) and that the container carries `logging=promtail` and is on
  `ekos-net`.
- **Restarting repeatedly** → [restart loop](#restart-loop).

### Total API outage
<a id="total-api-outage"></a>

No `ekos-api` replica is healthy. The application is fully unavailable.

```bash
$C ps api
$C logs --tail 200 api
$C exec api curl -s http://localhost:4000/health/ready | jq
```

Most common causes, in order:

1. **A dependency is down.** `/health/ready` names the failing component. Fix
   Postgres or Redis first — the API cannot serve without them.
2. **A bad deploy.** `./infrastructure/scripts/rollback.sh` — see
   [failed deploy](#failed-deploy).
3. **Configuration error.** A missing required env var makes bootstrap exit; the
   logs say which.

If a rollback is not immediately possible, scaling up can restore capacity while
you diagnose: `$C up -d --scale api=4 api`.

### Total AI outage
<a id="total-ai-outage"></a>

Document processing, search, chat, graph and agent endpoints are all down. The
Node API's auth and CRUD may still be serving.

```bash
$C logs --tail 200 ai
$C exec ai curl -s http://localhost:8000/health/ready | jq
```

The AI container has a **180 s health start period** because loading the
sentence-transformers model takes tens of seconds. If it is stuck in `starting`,
give it time before intervening. Repeated OOM during startup means
`AI_MEMORY_LIMIT` is below the ~1.5 GB the model needs plus working set.

### Probe failure
<a id="probe-failure"></a>

A black-box probe fails while metrics may still look healthy — that combination
means the process is up but its listener is unreachable.

```bash
$M exec blackbox-exporter wget -qO- 'http://localhost:9115/probe?target=http://api:4000/health/live&module=http_2xx'
$C exec nginx curl -sv http://api:4000/health/live
```

Check for a network mismatch (service not on `ekos-net`), a wrong port, or an
IPv6 resolution issue — the blackbox modules force IPv4 for exactly this reason.

### Readiness failure
<a id="readiness-failure"></a>

`/health/ready` returns 503: Postgres or Redis is unreachable *from the API*.

```bash
$C exec api curl -s http://localhost:4000/health/ready | jq .components
```

The response names the component and the error. Verify from the API's own
network namespace rather than the host — a working `psql` on the host proves
nothing about container DNS.

---

## API health

### API error rate
<a id="api-error-rate"></a>

5xx rate above 1% (warning) or 5% (critical).

```bash
# Which route?
# Grafana → EKOS / 2. Node API Performance → "5xx Rate by Route"
$C logs --tail 300 api | grep -i error
```

Then in Loki:

```logql
{service="ekos-api", level="error"} | json | line_format "{{.message}}"
```

- **One route only** → an application bug or a bad input pattern. Correlate with
  the last deploy (the Grafana `Deployments` annotation marks them).
- **All routes** → a shared dependency. Check `ekos_dependency_up` and the
  Infrastructure dashboard.
- **Started at a deploy** → roll back.

### API latency
<a id="api-latency"></a>

p95 > 2 s for 10 min, or p99 > 10 s for 5 min.

Work through in this order — the answer is usually the first one that is abnormal:

```promql
nodejs_eventloop_lag_p99_seconds     # blocked event loop → not a scaling problem
ekos:container_cpu_cores             # genuine saturation → scale
pg_stat_activity_count               # pool exhaustion
ekos:api_route_latency_p95:5m        # is it one route?
ekos_ai_service_request_duration_seconds  # is the AI service the cause?
```

The latency **heatmap** on the API dashboard is more informative than the
percentile line: two distinct bands mean a fast path and a slow path, which
percentiles average into a single misleading number.

### Event loop lag
<a id="event-loop-lag"></a>

Synchronous CPU work is blocking Node's event loop. Every concurrent request on
that replica slows down regardless of what it is doing, so this looks like
"everything got slow" while CPU may appear moderate.

Usual causes here: large JSON serialisation (an unpaginated list endpoint),
PDF/Excel report rendering, or crypto in the request path.

```bash
# Confirm the lag is on API replicas, not workers
# Grafana → API Performance → "Event Loop Lag (p99)"
```

Immediate mitigation: scale `api` replicas to spread the load. Real fix: move
the blocking work to `api-worker` (report generation already runs there —
confirm nothing is triggering it inline).

### Rate limiting
<a id="rate-limiting"></a>

More than 10 429/s for 10 min.

```logql
{service="ekos-nginx"} | json | status = "429" | line_format "{{.remote_addr}} {{.uri}}"
```

- **Concentrated on one IP** → abuse. Block at the edge or upstream firewall.
- **Spread across many clients** → the limit is too low for legitimate traffic.
  Raise the relevant `RATE_LIMIT_*` in `.env.production` and redeploy the edge:
  `$C up -d nginx`.

Do not treat 429s as errors by default; the limiter working is correct behaviour.

---

## AI and LLM

### AI error rate
<a id="ai-error-rate"></a>

```bash
$C logs --tail 300 ai | grep -i error
$C exec ai curl -s http://localhost:8000/health/ready | jq
```

`degraded` is expected when Neo4j is down — graph and agent endpoints return 503
individually while documents, search and chat keep working. That is by design in
`api/main.py`, not a fault to fix under time pressure.

### AI latency
<a id="ai-latency"></a>

p95 > 30 s. The threshold is deliberately generous because agent runs and hybrid
search are legitimately slow.

```promql
ekos_ai_pipeline_stage_duration_seconds   # which stage?
ekos:llm_latency_p95:5m                   # is it the provider?
```

If the LLM is fine but retrieval is slow, look at embedding-model contention
(`AI_REPLICAS` is 1 by design) and the ChromaDB volume's I/O.

### LLM provider failing
<a id="llm-failure"></a>

More than 20% of LLM calls failing. RAG answers and every agent node depend on
this.

```bash
$C logs --tail 200 ai | grep -iE "sambanova|llm|401|403|429"
$C exec ai curl -s http://localhost:8000/health/ready | jq .components.llm
```

1. **401/403** → the API key is invalid, revoked or rotated. Update
   `SAMBANOVA_API_KEY` and redeploy `ai` and `ai-worker`.
2. **429** → [rate limited](#llm-rate-limit).
3. **5xx / timeouts** → provider-side outage. Nothing to fix locally; the
   platform's non-AI functionality is unaffected. Communicate the degradation.

Note that `/health/ready` reports *configuration* only — it never calls the
provider, because a live completion on every probe would burn tokens and
eventually trip the rate limit, making a healthy service look unready. Provider
health comes from `ekos_ai_llm_requests_total{outcome="error"}` on real traffic.

### LLM rate limited
<a id="llm-rate-limit"></a>

Sustained throttling means the workload exceeds the account quota. Retries with
backoff absorb bursts, not a sustained excess.

Options, in order of preference: reduce concurrency
(`CELERY_CONCURRENCY`, `WORKFLOW_QUEUE_CONCURRENCY`), lower the edge's
`RATE_LIMIT_AI` to shed load earlier and more cheaply, or raise the provider
quota.

### Token budget
<a id="token-budget"></a>

Burn rate above budget. This is a cost guardrail, not a reliability signal — a
runaway agent loop or retry storm shows up here long before it shows up on an
invoice.

```promql
sum by (provider, model, direction) (ekos:llm_tokens_per_hour)
```

A jump in the `prompt` direction specifically means retrieved context grew —
suspect a reranking or compression regression rather than more user traffic.

### ChromaDB failure
<a id="chromadb-failure"></a>

ChromaDB is embedded and persistent, so failures are almost always the storage
volume, not a network problem.

```bash
$C exec ai df -h /app/apps/ai/storage
$C exec ai ls -la /app/apps/ai/storage/chromadb
$C exec ai curl -s http://localhost:8000/health/ready | jq .components.chromadb
```

- **Disk full** → [disk space](#disk-space).
- **Read-only or permission denied** → the volume is owned by the wrong uid. The
  container runs as 1001:
  `docker run --rm -v ekos_ai_storage:/d alpine chown -R 1001:1001 /d`
- **Corrupt index after an unclean shutdown** → restore
  (`restore-chromadb.sh --latest`) or re-run ingestion; vectors are derived data
  and can be rebuilt from the documents in Postgres.

---

## Queues and workflows

### Queue backlog
<a id="queue-backlog"></a>

Depth > 500 for 15 min. Arrival exceeds processing.

```bash
$C exec api-worker curl -s http://localhost:4001/health/queue | jq
```

**Check the oldest-job age too.** High depth with a low age is a spike draining
normally; that is not a problem. Scale workers when the age is also climbing:

```bash
$C up -d --scale api-worker=4 api-worker
# or raise WORKFLOW_QUEUE_CONCURRENCY and redeploy
```

### Queue stalled
<a id="queue-stalled"></a>

Oldest job > 15 min **and** nothing active. Jobs are waiting while no worker
processes anything — this is the distinguishing test between busy and broken.

```bash
$C ps api-worker
$C logs --tail 200 api-worker
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" -n 3 ping'
```

1. **No worker running** → [no workers](#no-workers).
2. **Workers running but idle** → they lost their Redis connection. Restart:
   `$C restart api-worker`.
3. **A job is wedged** → find it and its lock:
   ```bash
   $C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" -n 3 keys "bull:workflow-execution:*"' | head
   ```
   A stalled job is retried by BullMQ after its lock expires. If one job wedges
   repeatedly, remove it and investigate the workflow definition.

### No workers
<a id="no-workers"></a>

Nothing is consuming a queue. Scheduled triggers and executions accumulate
silently.

```bash
$C ps api-worker
$C logs --tail 100 api-worker
$C up -d api-worker
```

If the container starts and exits, the logs name the failing dependency. Note
that `api-worker` sets `RUN_MIGRATIONS=false` by design — it will not wait for
migrations, so a schema mismatch surfaces as a runtime error, not a startup one.

### Queue job failures
<a id="queue-failures"></a>

Failed jobs are retained deliberately for the dead-letter view. **Inspect before
requeuing**, or the same failure is replayed in a loop.

```logql
{service="ekos-api-worker", level="error"} |= "job failed"
```

Use the DLQ view in the application UI to requeue after fixing the cause.

### Scheduler leader count wrong
<a id="scheduler-leader"></a>

`sum(ekos_scheduler_leader) != 1`. Both directions are real faults:

- **0** → scheduled triggers are not firing at all.
- **>1** → the Redis lease has split and every scheduled workflow fires multiple
  times.

```bash
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" -n 3 GET ekos:scheduler:leader'
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" -n 3 TTL ekos:scheduler:leader'
$C logs api-worker | grep -i lease
```

**Zero leaders:** normally transient during a deploy (one lease TTL, 30 s). If
persistent, Redis db 3 is unreachable from the workers, or every worker has
`SCHEDULER_ENABLED=false`.

**More than one:** should be impossible — acquisition is `SET NX PX` and renewal
is a compare-and-extend Lua script. Check that all replicas share one Redis
instance and one `SCHEDULER_LEASE_KEY`; two Redis instances would each grant a
lease. To force a clean election:

```bash
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" -n 3 DEL ekos:scheduler:leader'
$C restart api-worker
```

---

## Datastores

### Postgres down
<a id="postgres-down"></a>

Every service depends on Postgres. Treat as a full outage.

```bash
$C ps postgres
$C logs --tail 200 postgres
$C exec postgres pg_isready -U "$POSTGRES_USER"
```

- **Won't start** → read the logs. Common: disk full, corrupt WAL, or a
  `postgresql.conf` error after an edit.
- **Disk full** → [disk space](#disk-space). Postgres stops accepting writes
  before the filesystem is completely full.
- **Data corruption** → [Disaster Recovery](./DISASTER_RECOVERY.md).

### Postgres connections
<a id="postgres-connections"></a>

Above 80% of `max_connections` (200). Exhaustion presents as **request
timeouts**, not database errors, which makes it easy to misdiagnose as an API
problem.

```sql
SELECT state, count(*) FROM pg_stat_activity GROUP BY state;
SELECT usename, count(*) FROM pg_stat_activity GROUP BY usename;
```

Total connections ≈ `(API_REPLICAS + WORKER_REPLICAS) × DB_POOL_SIZE` plus the
Python pools. Either reduce `DB_POOL_SIZE`, reduce replicas, or add a pooler
(PgBouncer) — raising `max_connections` costs memory per connection and only
defers the problem.

Kill idle-in-transaction sessions if one client is leaking them:

```sql
SELECT pg_terminate_backend(pid) FROM pg_stat_activity
WHERE state = 'idle in transaction' AND state_change < now() - interval '10 minutes';
```

### Postgres slow queries
<a id="postgres-slow-queries"></a>

A transaction running >5 min holds locks and blocks autovacuum, degrading the
whole database rather than just that query.

```sql
SELECT pid, now()-xact_start AS age, state, left(query, 120)
FROM pg_stat_activity WHERE state <> 'idle' ORDER BY age DESC LIMIT 10;

SELECT calls, round(mean_exec_time::numeric,1) AS mean_ms, left(query,120)
FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 15;
```

`statement_timeout` is intentionally 0 globally, because Phase 5 report
generation and analytics aggregations are legitimately long. Set a per-role limit
rather than a blanket cap.

### Postgres replication
<a id="postgres-replication"></a>

Lag > 60 s means a failover would lose recent writes.

```sql
SELECT client_addr, state, sent_lsn, replay_lsn,
       pg_wal_lsn_diff(sent_lsn, replay_lsn) AS bytes_behind
FROM pg_stat_replication;
```

Usually replica I/O or network saturation. Check `wal_keep_size` is large enough
that the replica has not fallen off the WAL entirely.

### Redis down
<a id="redis-down"></a>

Takes out the cache (db 0), BullMQ queues (db 3), the Celery broker (db 1/2) and
the scheduler lease simultaneously.

```bash
$C logs --tail 200 redis
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" ping'
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" info persistence'
```

Persistence is AOF `everysec` + RDB, so at most ~1 s of queue state is lost on a
crash. If AOF is truncated, `aof-load-truncated yes` lets it start and recover.

### Redis memory
<a id="redis-memory"></a>

Above 85% of `maxmemory`. **Policy is `noeviction` on purpose** — evicting a
BullMQ key would silently destroy a pending workflow execution, so a full
instance returns errors instead.

```bash
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" info memory'
$C exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" info keyspace'
```

- **db 0 (cache) is the bulk** → shorten cache TTLs, or add a second Redis with
  `allkeys-lru` for the cache. Do **not** change this instance's policy.
- **db 3 (queues) is the bulk** → completed jobs are retained 7 days / 1000 by
  Phase 5 config; failed jobs are retained indefinitely for the DLQ. Triage and
  clear failed jobs.
- **Fragmentation** (`mem_fragmentation_ratio` high with flat key count) →
  `activedefrag` is enabled and will reclaim it.

### Redis connections
<a id="redis-connections"></a>

`maxclients` reached. Each API/worker replica opens several connections
(cache client, BullMQ, lease). Reduce replicas or raise `maxclients` in
`infrastructure/redis/redis.conf`.

### Neo4j down
<a id="neo4j-down"></a>

**Warning, not critical.** The AI service degrades graph and agent endpoints to
503 while documents, search and chat keep working.

```bash
$C logs --tail 200 neo4j
$C exec neo4j cypher-shell -u neo4j -p "$NEO4J_PASSWORD" 'RETURN 1;'
```

Neo4j has a 60 s health start period. If it will not start, check heap +
page cache against `NEO4J_MEMORY_LIMIT` — their sum must fit inside it.

### Neo4j performance
<a id="neo4j-performance"></a>

Page cache hit ratio degraded: the graph no longer fits in cache, so traversals
hit disk and latency rises by an order of magnitude. This is the dominant Neo4j
performance lever.

Raise `NEO4J_PAGECACHE` (and `NEO4J_MEMORY_LIMIT` with it).

---

## Resources

### High CPU
<a id="high-cpu"></a>

```bash
docker stats --no-stream
# Grafana → EKOS / 5. Infrastructure → "CPU by Container"
```

This platform legitimately spikes CPU during embedding generation and report
rendering, which is why the alert waits 15 min. Attribute the load first: if it
is `ai`/`ai-worker` during ingestion, it is working as intended.

### High memory
<a id="high-memory"></a>

The embedding model holds ~1.5 GB resident *per AI replica*. Check replica counts
before adding host memory.

```bash
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}"
```

### Container OOM
<a id="container-oom"></a>

A container hitting its own cgroup limit is killed and restarted **even while the
host has memory free**, which looks like a random crash.

```bash
docker inspect --format '{{.State.OOMKilled}} {{.RestartCount}}' <container>
```

Raise the relevant `*_MEMORY_LIMIT`. For `ai-worker`, persistent growth over time
is the PyMuPDF/torch pattern that `CELERY_MAX_TASKS_PER_CHILD` exists to bound —
lower it.

### Restart loop
<a id="restart-loop"></a>

More than 3 restarts in 15 min. With `restart: unless-stopped` a crash loop is
otherwise invisible — the service appears up between restarts.

```bash
docker inspect --format '{{.RestartCount}} {{.State.ExitCode}} {{.State.OOMKilled}}' <container>
$C logs --tail 200 <service>
```

Exit code 137 = SIGKILL (usually OOM), 143 = SIGTERM, 1 = application error.

### Disk space
<a id="disk-space"></a>

At 100% Postgres stops accepting writes and ChromaDB index writes fail.

```bash
df -h
docker system df -v
du -sh /var/lib/docker/volumes/* 2>/dev/null | sort -rh | head
```

Reclaim, safest first:

```bash
docker image prune -af --filter 'until=168h'   # safe
docker builder prune -af                        # safe
# Prometheus/Loki retention: lower PROMETHEUS_RETENTION_SIZE / LOKI_RETENTION_PERIOD
# Old backups: infrastructure/backup honours BACKUP_RETENTION_* on each run
```

**Never** run `docker system prune --volumes` — it deletes the database volumes.

Growth sources here: document storage, ChromaDB indexes, Postgres WAL archive,
Loki chunks, Prometheus TSDB, generated reports.

---

## Edge and security

### TLS renewal
<a id="tls-renewal"></a>

Renewal normally happens automatically at 30 days remaining, so a 14-day alert
means renewal is failing.

```bash
$C --profile tls logs certbot --tail 100
$C run --rm certbot renew --dry-run
```

Common causes: DNS no longer resolves to this host, port 80 blocked (the HTTP-01
challenge needs it), or the `certbot_webroot` volume not shared with the edge.
See [Deployment Guide §3](./DEPLOYMENT_GUIDE.md#3-tls-certificates).

### NGINX dropped connections
<a id="nginx-dropped-connections"></a>

`accepted - handled > 0` means connections are dropped before a response —
`worker_connections` or file-descriptor exhaustion.

```bash
$C exec nginx cat /proc/1/limits | grep -i files
```

Raise `NGINX_WORKER_CONNECTIONS`; `worker_rlimit_nofile` is already 65535 and
must stay ≥ 2× worker_connections (one fd for the client, one for the upstream).

### Authentication failure spike
<a id="auth-failure-spike"></a>

Elevated 401s on login — possible credential stuffing.

```logql
{service="ekos-nginx"} | json | uri =~ ".*/auth/login" | status = "401"
  | line_format "{{.remote_addr}}"
```

The edge's 5 r/m auth limit should absorb it. If the rate stays high the attack
is distributed across IPs: block the source ranges upstream, and consider
enforcing MFA / account lockout at the application level.

---

## Deploys

### Failed deploy
<a id="failed-deploy"></a>

`deploy.sh` rolls back automatically when its own health check fails. Manual
recovery:

```bash
./infrastructure/scripts/rollback.sh --list
./infrastructure/scripts/rollback.sh --tag <previous>
```

If the **rollback also fails**, the problem is probably not the release:

```bash
$C ps
$C logs --tail 200 api
./infrastructure/scripts/health-check.sh
```

Work outward: datastores first (they have no application dependencies), then
`ai`, then `api`, then the edge.

**If a migration is the cause**, a code-only rollback may not be enough — the old
code will be running against a newer schema. That is safe for additive changes
and unsafe for a new `NOT NULL` column, a dropped/renamed column, or a tightened
constraint. Only then use `rollback.sh --with-database`, which restores from the
pre-deploy backup and **discards every write since**. Communicate before doing
it.

---

## Observability pipeline

### Prometheus rules
<a id="prometheus-rules"></a>

A failing rule means the alerts derived from it are silently not evaluating —
the dangerous case where monitoring looks healthy.

```bash
$M logs prometheus --tail 100
docker run --rm -v "$PWD/infrastructure/monitoring/prometheus:/cfg:ro" \
  -v "$PWD/infrastructure/monitoring/prometheus/rules:/etc/prometheus/rules:ro" \
  --entrypoint promtool prom/prometheus:v2.55.1 check config /cfg/prometheus.yml
```

### Prometheus TSDB
<a id="prometheus-tsdb"></a>

Compaction failing — usually disk pressure or corruption in the metrics volume.
Check free space first. If the TSDB is corrupt, metrics history is expendable:
stop Prometheus, remove the volume, restart. Alerting resumes immediately;
recording-rule history restarts.

### Alertmanager delivery
<a id="alertmanager-delivery"></a>

**Highest-priority observability failure**: alerts are firing but nobody is being
told.

```bash
$M logs alertmanager --tail 100
ls -l infrastructure/monitoring/generated/secrets/
```

Each integration reads its credential from a file. An empty file disables that
receiver — `render-monitoring-config.sh` warns when one is empty. Re-render after
changing `.env.production`:

```bash
./infrastructure/scripts/render-monitoring-config.sh
$M restart alertmanager
```

### Loki ingestion
<a id="loki-ingestion"></a>

Loki rejecting writes means logs are being dropped.

```bash
$M logs loki --tail 100 | grep -iE "rate|limit|out of order"
$M logs promtail --tail 100
```

- **Rate limit** → raise `LOKI_INGESTION_RATE_MB` / `LOKI_INGESTION_BURST_MB`, or
  reduce log volume (the `drop` stages in the Promtail config already discard
  probe traffic).
- **Out-of-order timestamps** → host clock skew. Check NTP.
- **Too many streams** → a label with unbounded values was added. Labels must be
  `service`, `role`, `level`, `project`, `version`, `environment` only.

### OTel drops
<a id="otel-drops"></a>

Informational. Sampling or queue overflow; traces are incomplete but there is no
user-facing impact. Raise `OTEL_MEMORY_LIMIT` or lower
`OTEL_SAMPLING_PERCENTAGE`.

---

## Related documents

- [Deployment Guide](./DEPLOYMENT_GUIDE.md)
- [Disaster Recovery](./DISASTER_RECOVERY.md)
- [Troubleshooting](./TROUBLESHOOTING.md) — symptom-driven, for problems with no alert
- [Architecture](./ARCHITECTURE_PRODUCTION.md)
