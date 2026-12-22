# EKOS Production Architecture

Deployment topology, network boundaries, data flows and observability wiring for
the production stack. For application-level architecture (RAG pipeline, agent
graph, workflow engine) see `ARCHITECTURE.md` and the phase completion reports.

---

## 1. Deployment topology

```
                                  Internet
                                     │
                                     │ 443/tcp (TLS 1.2/1.3)  80 → 301 redirect
                                     ▼
  ┌──────────────────────────────────────────────────────────────────────────┐
  │  network: ekos-edge          (the only network reachable from outside)    │
  │  ┌────────────────────────────────────────────────────────────────────┐  │
  │  │  nginx  (edge)                                                     │  │
  │  │    TLS termination · HSTS · CSP · rate limiting · gzip             │  │
  │  │    proxy cache (static 365d, api 30s) · load balancing             │  │
  │  │    cap_drop: ALL, cap_add: CHOWN SETGID SETUID NET_BIND_SERVICE    │  │
  │  └────────────────────────────────────────────────────────────────────┘  │
  └──────────────────────────────────┬───────────────────────────────────────┘
                                     │
  ┌──────────────────────────────────┼───────────────────────────────────────┐
  │  network: ekos-net               │        (no published host ports        │
  │                                  │         except the edge's 80/443)      │
  │        ┌─────────────────────────┼──────────────────────┐                 │
  │        │                         │                      │                 │
  │  /api/v1/…                   /api/…                    /…                 │
  │        ▼                         ▼                      ▼                 │
  │  ┌───────────┐            ┌────────────┐        ┌──────────────┐          │
  │  │    ai     │            │    api     │        │     web      │          │
  │  │ FastAPI   │◄───────────│  Express   │        │ nginx static │          │
  │  │ :8000     │  HTTP only │  :4000     │        │ :8080        │          │
  │  │ ×1        │            │  ×2        │        │ ×1           │          │
  │  │ uid 1001  │            │ uid 1001   │        │ uid 101      │          │
  │  │ WORKERS   │            │ WORKERS=   │        │ read_only    │          │
  │  │  n/a      │            │  false     │        │ + tmpfs      │          │
  │  └─────┬─────┘            └──────┬─────┘        └──────────────┘          │
  │        │                         │                                        │
  │  ┌─────▼──────┐           ┌──────▼────────┐                               │
  │  │ ai-worker  │           │  api-worker   │                               │
  │  │  Celery    │           │  BullMQ ×2    │                               │
  │  │  ×1        │           │  + cron       │                               │
  │  │            │           │  (1 leader,   │                               │
  │  │            │           │   Redis lease)│                               │
  │  └─────┬──────┘           └──────┬────────┘                               │
  │        │                         │                                        │
  │  ══════╪═════════════════════════╪══════════════ datastores ══════════════ │
  │        │                         │                                        │
  │  ┌─────▼─────┐  ┌────────────────▼──┐  ┌──────────┐  ┌─────────────────┐  │
  │  │  neo4j    │  │     postgres      │  │  redis   │  │ chromadb        │  │
  │  │  :7687    │  │     :5432         │  │  :6379   │  │ (EMBEDDED in    │  │
  │  │  :2004    │  │  Prisma + Alembic │  │ db0 cache│  │  ai_storage —   │  │
  │  │  metrics  │  │  co-owned schema  │  │ db1/2 celery│ not a container)│  │
  │  │           │  │  WAL archiving    │  │ db3 bullmq│ │                 │  │
  │  └───────────┘  └───────────────────┘  └──────────┘  └─────────────────┘  │
  └──────────────────────────────────────────────────────────────────────────┘
```

### Why two networks

Only `nginx` joins `ekos-edge`. Everything else lives on `ekos-net`. A compromise
of the internet-facing container therefore cannot reach Postgres directly — it
would first have to pivot through the edge process itself.

The datastores publish **no host ports**. In development they are published for
tooling convenience; in production that would be an internet-facing database.
Use `docker compose exec` or an SSH tunnel.

### Process role split

| Service | `WORKERS_ENABLED` | `SCHEDULER_ENABLED` | `RUN_MIGRATIONS` |
| --- | --- | --- | --- |
| `api` | `false` | `false` | **`true`** (sole Prisma owner) |
| `api-worker` | `true` | `true` (lease-guarded) | `false` |
| `ai` | n/a | n/a | **`true`** (sole Alembic owner) |
| `ai-worker` | n/a | n/a | `false` |

Three problems this solves:

1. **Latency isolation.** Report rendering and workflow execution are CPU-heavy.
   In one process they add event-loop lag to every concurrent API response.
2. **Scaling correctness.** `--scale api=4` would otherwise multiply worker
   concurrency by four.
3. **Migration races.** Exactly one container per tool applies migrations, so
   concurrent `migrate deploy` / `alembic upgrade head` cannot contend.

### The cron scheduler lease

Phase 5 documented this as a Phase 6 blocker: `cronScheduler` ran unguarded in
every process, so N replicas fired every scheduled trigger N times — and each
firing enqueues a real workflow execution.

`apps/api/src/jobs/schedulerLease.ts` holds an expiring Redis key
(`ekos:scheduler:leader`, 30 s TTL, renewed every 10 s via a compare-and-extend
Lua script). One replica wins and starts the scheduler; the rest stand by.

An **expiring lease**, not a lock: a plain `SETNX` lock leaks forever if the
holder is OOM-killed, whereas a lease a dead leader stops renewing is released
automatically. On a Redis outage the holder deliberately steps down — two
schedulers are worse than none.

`sum(ekos_scheduler_leader) != 1` is a critical alert, firing in both directions.

---

## 2. Request paths

### Routing

Longest-prefix matching makes the split unambiguous:

| Prefix | Upstream | Notes |
| --- | --- | --- |
| `/api/v1/chat/*stream*` | `ai` | `proxy_buffering off`, gzip off, 600 s timeout — buffering holds tokens back and defeats SSE entirely |
| `/api/v1/documents` (POST) | `ai` | `proxy_request_buffering off` streams uploads through instead of spooling to the edge's disk |
| `/api/v1/(agents\|graph)/` | `ai` | 300 s read timeout |
| `/api/v1/` | `ai` | Search, chunks, embeddings |
| `/api/auth/(login\|register\|…)` | `api` | Strictest limit: 5 r/m — the credential-stuffing surface |
| `/api/webhooks/` | `api` | 30 r/s, 1 MB body cap |
| `/api/reports/*/download` | `api` | Unbuffered stream |
| `/api/events/` | `api` | WebSocket/SSE upgrade, 3600 s |
| `/api/` | `api` | 50 r/s, 30 s cache for unauthenticated GETs only |
| `/assets/`, static extensions | `web` | Edge-cached 365 d, `immutable` |
| `/` | `web` | `no-store` — index.html carries hashed bundle names, so a stale copy strands browsers on deleted bundles |

`/api/v1` is strictly longer than `/api`, so AI routes never leak into the Node
API or vice versa.

### The Connection header

`snippets/proxy-params.conf` sets `Connection: $connection_upgrade`, mapped as:

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;   # WebSocket handshake
    ''      '';        # empty → upstream keepalive reuse
}
```

The common recipe maps the empty case to `close`, which tears down the upstream
connection after every request and negates the keepalive pools. Mapping to `''`
covers both cases in one directive, so no location needs its own override —
which also avoids emitting two conflicting `Connection` headers (nginx treats a
repeated directive at the same level as a configuration error, not an override).

### AI consumption boundary

The Node API reaches Phase 3/4 functionality **only** over HTTP, via
`aiServiceClient` → `http://ai:8000/api/v1`. No shared database access, no
reimplemented logic. `ekos_ai_service_requests_total` / `_duration_seconds`
instrument that boundary from the Node side, so an AI-caused failure is
attributable without inspecting the Python service.

---

## 3. Data stores and ownership

| Store | Contents | Rebuildable? | Backup method |
| --- | --- | --- | --- |
| **Postgres** | Users, orgs, documents, chunks metadata, workflows, executions, approvals, notifications, reports, audit, chat, agent sessions | **No — authoritative** | `pg_dump -Fc` + globals + WAL archive |
| **Redis** | Cache (db 0), Celery broker/results (db 1/2), BullMQ queues + scheduler lease (db 3) | Cache yes, **queues no** | AOF `everysec` + RDB |
| **Neo4j** | 17 node labels, 15 relationship types | Yes, by re-running Phase 4 extraction (costs LLM calls) | `neo4j-admin dump` (offline) or APOC Cypher export (online) |
| **ChromaDB** | Vectors, embedded in `ai_storage` | Yes, by re-embedding | `tar` of the volume, `--quiesce` for consistency |
| **`ai_storage`** | **Original uploaded documents**, BM25 cache, embedding cache | Documents: **no** | Same archive |
| **`api_storage`** | Generated PDF/XLSX/CSV reports | No (data has moved on) | `tar` of the volume |

Postgres is dumped **first** in `backup-all.sh`: if the window is cut short, the
irreplaceable data is already safe.

### Redis eviction policy

`maxmemory-policy noeviction`, deliberately not `allkeys-lru`. Evicting a cache
key is a cache miss; evicting a BullMQ key silently destroys a pending workflow
execution. With `noeviction` a full instance returns errors instead — loud and
recoverable. If cache growth becomes a problem the correct fix is a second Redis
instance, not relaxing this policy.

---

## 4. Monitoring architecture

```
  ┌─────────── metrics ───────────┐   ┌──────── logs ────────┐  ┌── traces ──┐
  │                               │   │                      │  │            │
  │ api /metrics        (4000)    │   │ container stdout     │  │ OTLP HTTP  │
  │ api-worker /metrics (4001)    │   │        │             │  │  :4318     │
  │ ai  /metrics        (8000)    │   │        ▼             │  │     │      │
  │ node-exporter       (9100)    │   │   promtail           │  │     ▼      │
  │ cadvisor            (8080)    │   │  (docker_sd, label   │  │ otel-      │
  │ postgres-exporter   (9187)    │   │   logging=promtail)  │  │ collector  │
  │ redis-exporter      (9121)    │   │  parses winston JSON │  │            │
  │ neo4j native        (2004)    │   │  + structlog + nginx │  │ memory_    │
  │ nginx-exporter      (9113)    │   │  json_combined       │  │  limiter   │
  │ blackbox probes     (9115)    │   │  multiline traceback │  │ redaction  │
  │ otel-collector      (8889)    │   │  stitching           │  │ tail       │
  │        │                      │   │        │             │  │  sampling  │
  └────────┼──────────────────────┘   └────────┼─────────────┘  └─────┬──────┘
           ▼                                   ▼                      │
     ┌───────────┐                        ┌────────┐                  │
     │Prometheus │                        │  Loki  │◄─────────────────┘
     │ 30d / 20GB│                        │  30d   │   spans as events
     │ 50 alerts │                        └────┬───┘
     │ 26 recording rules                      │
     └─────┬─────┘                             │
           │                                   │
           ├──────────► Alertmanager ──► pager / Slack / email
           │             inhibition,
           │             grouping
           ▼                                   ▼
     ┌──────────────────────────────────────────────┐
     │  Grafana  (5 provisioned dashboards)         │
     │  Prometheus + Loki + Postgres datasources    │
     │  trace_id / request_id derived-field pivots  │
     └──────────────────────────────────────────────┘
```

### Instrumentation approach

Application metrics are **observational only** — they record what already
happens and change no Phase 1–5 behaviour:

| Layer | Module | Exposes |
| --- | --- | --- |
| Node HTTP | `middlewares/metricsMiddleware.ts` | Latency histogram, throughput, in-flight gauge, payload sizes |
| Node queues | `observability/queueMetrics.ts` | Depth by state, oldest-waiting-job age, worker count |
| Node health | `observability/healthChecks.ts` | `ekos_dependency_up`, probe latency |
| Node runtime | `prom-client` defaults | Event-loop lag, heap, GC, fds, CPU |
| Python HTTP | `observability/metrics.py` ASGI middleware | Latency, throughput, exceptions |
| Python domain | `record_llm_call` / `record_pipeline_stage` / `record_vector_operation` | LLM outcome + tokens, pipeline stage timing, ChromaDB ops |

### Cardinality discipline

Route labels come from the **matched route pattern**, never the raw URL. When
nothing matched — which includes every 401, because auth middleware
short-circuits before routing — the path is sanitised (`UUID → :id`,
digits → `:n`, unusual segments → `:val`) and the number of distinct sanitised
labels is capped at 200, overflowing to `other`. Without this, a scanner probing
random URLs would mint one time series per URL.

Loki labels are `service`, `role`, `level`, `project`, `version`, `environment`
only. Request ids, user ids and document ids stay in the log line, where LogQL
can still grep them, because each unique label combination is a separate stream
with its own index entry and in-memory chunk.

### Queue metrics are polled, not event-driven

Queue depth is a property of Redis, not of any one process. Counting locally
observed job events would under-report on every replica once the API is scaled,
and report zero on a replica running no workers. `getJobCounts()` asks Redis, so
every replica reports the same value and PromQL uses `max by (queue)` — summing
would multiply the true depth by the replica count.

### Alert design

50 rules across 8 groups. Every rule has a `for:` clause longer than a normal
deploy, and a `runbook` annotation pointing at `docs/RUNBOOK.md`.

Alertmanager **inhibition** suppresses downstream consequences: a
`PostgresDown` silences the api/ai/queue alerts it causes; `QueueStalled`
silences `QueueBacklogGrowing` on the same queue; critical silences the matching
warning. Without this, one host failure produces dozens of pages that all
describe the same incident and bury the root cause.

Notable rules and why they exist:

| Alert | Signal |
| --- | --- |
| `QueueStalled` | `oldest_job_age > 900 AND active == 0` — the only test that distinguishes "busy" from "broken"; depth alone cannot |
| `SchedulerLeaderCountWrong` | `!= 1` — 0 means nothing is scheduling, >1 means duplicate firing |
| `ApiEventLoopBlocked` | Node saturation invisible to CPU metrics |
| `DiskWillFillIn24h` | `predict_linear` — catches slow growth while there is time to act |
| `AlertmanagerNotificationsFailing` | Alerts firing but nobody being told |
| `LlmProviderRateLimited` | A 429 storm from SambaNova otherwise looks like an application outage |

### Tracing

Disabled unless `OTEL_ENABLED=true`. The Node bootstrap must be **preloaded**:

```
NODE_OPTIONS="--require ./apps/api/dist/observability/tracing.js"
```

Auto-instrumentation works by intercepting `require()`. If express, pg or ioredis
are already in the require cache when the SDK starts, they are never patched and
traces come back empty — which is what importing it from the top of `index.ts`
would cause, since the emitted CommonJS places it after the other imports.

Tail sampling keeps **all** errors, all requests over 2 s, and all
agent/graph/chat/workflow routes; the remaining healthy traffic is sampled at
`OTEL_SAMPLING_PERCENTAGE` (10%). Head-based sampling would drop most errors,
because errors are rare.

Redaction happens in the collector, outside the services, so it cannot be
bypassed by a new call site: `Authorization`, `Cookie`, `Set-Cookie`, API keys,
DB statement parameters, URL query strings, and — critically —
`gen_ai.prompt` / `gen_ai.completion`, which would otherwise persist customer
document content in traces.

---

## 5. Security boundaries

```
  Layer 1  Edge      TLS 1.2/1.3 · HSTS preload · CSP (no unsafe-inline/eval
                     on script-src) · COOP/CORP · 6 rate-limit zones ·
                     per-IP connection cap · real-IP recovery · /metrics
                     restricted to internal CIDRs

  Layer 2  Network   two networks; datastores publish no host ports;
                     observability UIs bound to 127.0.0.1

  Layer 3  Container non-root (uid 1001 / nginx 101) · no-new-privileges ·
                     cap_drop ALL on the edge · read_only + tmpfs for web ·
                     tini as PID 1 · pinned image digests recorded in backups

  Layer 4  App       Helmet · JWT (separate access/refresh secrets) ·
                     express-rate-limit with correct client IPs ·
                     Zod validation · Prisma parameterised queries ·
                     RBAC + org scoping (Phase 1) · HMAC webhook verification

  Layer 5  Data      scram-sha-256 · data checksums · Redis requirepass +
                     dangerous commands disabled · encrypted backups ·
                     secrets never in images (.dockerignore excludes all .env)

  Layer 6  Supply    npm audit · pip-audit · Trivy (fs + 4 images + config) ·
             chain   Semgrep · CodeQL · Gitleaks + TruffleHog over full history ·
                     Checkov · SBOM + provenance attestation on every image
```

CI asserts three invariants that reviews miss: no datastore publishes a host
port, every production image runs as non-root (the edge's workers verified to
drop to `nginx`), and no `.env` or key material is committed.

---

## 6. Performance design

| Technique | Where |
| --- | --- |
| Edge caching | `static_cache` 2 GB / 365 d immutable; `api_cache` 512 MB / 30 s, bypassed whenever an `Authorization` header is present |
| Cache stampede control | `proxy_cache_lock` + `use_stale` + `background_update` |
| Compression | gzip level 6 over 30 MIME types; disabled on SSE where it would stall streaming |
| Upstream keepalive | 64/32/32-connection pools; `least_conn` for API and AI because request cost varies from 20 ms to 30 s |
| Connection pooling | Prisma `connection_limit` per replica, sized against `max_connections` |
| Postgres tuning | 1 GB `shared_buffers`, `random_page_cost=1.1` for SSD, `pg_stat_statements`, aggressive autovacuum for the high-churn Phase 5 tables |
| Redis tuning | `activedefrag`, lazy-free, 2 I/O threads, listpack thresholds sized for BullMQ payloads |
| Neo4j tuning | Page cache sized to hold the graph — the dominant lever; traversals hit disk once it does not |
| Worker recycling | `--max-tasks-per-child=50` bounds PyMuPDF/torch memory growth |
| Static assets | Content-hashed filenames, multi-stage build ships no Node runtime in the web image |
| Model warm-up | `EMBEDDING_MODEL_PRELOAD` bakes the model into the image, removing huggingface.co from cold start |

---

## 7. Kubernetes readiness

The design deliberately maps onto Kubernetes without rework:

| Already in place | Maps to |
| --- | --- |
| Distinct liveness / readiness / queue probes | `livenessProbe`, `readinessProbe` |
| Stateless `api`, lease-guarded scheduler | `Deployment` with `replicas > 1` |
| Non-root, `no-new-privileges`, dropped caps | `securityContext`, `PodSecurityStandards` |
| `SIGTERM` handling + `stop_grace_period` | `terminationGracePeriodSeconds` |
| All config from environment | `ConfigMap` / `Secret` |
| `/metrics` on every service | `ServiceMonitor` |
| Prometheus rules as YAML | `PrometheusRule` CRD |
| Grafana dashboards as JSON | ConfigMap provisioning |
| Migrations in a one-off container | `Job` / Helm `pre-upgrade` hook |

Remaining work for a Helm chart: convert compose services to Deployments,
replace `dns_sd_configs` with `ServiceMonitor`, move volumes to
`PersistentVolumeClaim`s, and switch ChromaDB to server mode before scaling the
AI tier past one replica.
