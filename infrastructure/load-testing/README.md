# EKOS Load Testing

k6 scripts for capacity planning, regression detection and pre-release validation.

## Prerequisites

1. **A dedicated load-test user.** Never run these against a real account.

   ```sql
   -- Create a load-test organisation and user through the app, then:
   -- (the password must satisfy the app's policy)
   ```

   Export the credentials:

   ```bash
   export BASE_URL=https://staging.ekos.example.com
   export TEST_EMAIL=loadtest@ekos.local
   export TEST_PASSWORD='...'
   ```

2. **Representative data.** An empty database gives meaningless results: search
   returns nothing, list endpoints return one page, and the query planner picks
   sequential scans because every table fits in memory. Load at least a few
   hundred documents and a few thousand workflow executions first.

3. **Never run against production without a maintenance window.** These tests
   deliberately push past configured rate limits and worker capacity.

## Scripts

| Script | Answers | Duration |
| --- | --- | --- |
| `api-load-test.js` | How much CRUD/analytics traffic does the Node API sustain within SLO? | ~9 min |
| `search-load-test.js` | How does hybrid search behave under concurrency? (RAG optional) | ~8 min |
| `workflow-load-test.js` | Does queue consumption keep pace with trigger arrival? | ~8 min |
| `spike-and-soak-test.js` | Does the platform *recover* from a spike? Does it degrade over hours? | 8 min / hours |

## Running

```bash
# Locally installed k6
k6 run infrastructure/load-testing/k6/api-load-test.js

# Via Docker, on the application network (bypasses the edge)
docker run --rm -i --network ekos-net \
  -e BASE_URL=http://api:4000 -e TEST_EMAIL -e TEST_PASSWORD \
  -v "$PWD/infrastructure/load-testing/k6:/scripts:ro" \
  grafana/k6 run /scripts/api-load-test.js

# Through the edge, against a bootstrap self-signed certificate
k6 run -e BASE_URL=https://localhost -e INSECURE_SKIP_TLS=true \
  infrastructure/load-testing/k6/api-load-test.js

# Workflow test (needs a PUBLISHED workflow without an approval node)
k6 run -e WORKFLOW_ID=<uuid> infrastructure/load-testing/k6/workflow-load-test.js

# Spike, then a 4-hour soak
k6 run -e TEST_TYPE=spike infrastructure/load-testing/k6/spike-and-soak-test.js
k6 run -e TEST_TYPE=soak -e SOAK_DURATION=4h infrastructure/load-testing/k6/spike-and-soak-test.js
```

### Streaming results into Prometheus

Puts the load test on the same dashboards as production traffic, so application
metrics and load metrics share one timeline:

```bash
k6 run --out experimental-prometheus-rw \
  -e K6_PROMETHEUS_RW_SERVER_URL=http://localhost:9090/api/v1/write \
  infrastructure/load-testing/k6/api-load-test.js
```

Requires Prometheus started with `--web.enable-remote-write-receiver`.

## Interpreting results

**Watch the dashboards, not just the k6 summary.** k6 tells you what the client
experienced; Grafana tells you why.

| Symptom | Look at | Likely cause |
| --- | --- | --- |
| p95 rises, CPU flat | `nodejs_eventloop_lag_p99_seconds` | Synchronous work blocking the loop (JSON serialisation, PDF/Excel rendering) |
| p95 rises, CPU high | `ekos:container_cpu_cores` | Genuine saturation — scale replicas |
| Many 429s | `RATE_LIMIT_*` in `.env.production` | The limiter is working; the test rate exceeds the configured budget |
| Errors climb, DB fine | `pg_stat_activity_count` vs `pg_settings_max_connections` | Connection pool exhaustion (`DB_POOL_SIZE` × replicas) |
| Workflow queue grows | `ekos:queue_depth`, `ekos:queue_oldest_job_age` | Worker capacity — raise `WORKER_REPLICAS` / `WORKFLOW_QUEUE_CONCURRENCY` |
| Search slow, LLM idle | `ekos_ai_pipeline_stage_duration_seconds` | Embedding or reranking, not the model |
| Latency never recovers after a spike | in-flight gauge, queue depth, container restarts | Something did not release — pool, worker, or a wedged connection |
| Memory climbs over a soak | `nodejs_heap_size_used_bytes`, `process_resident_memory_bytes` | Leak; for the Python side, `CELERY_MAX_TASKS_PER_CHILD` bounds it |

## Baselines

Record these after each release so regressions are visible. Numbers are
hardware-dependent — establish your own on the target host rather than treating
any table as a target.

| Metric | Where |
| --- | --- |
| API read p95 | `api-load-test.js` summary |
| API write p95 | `api-load-test.js` summary |
| Search p95 | `search-load-test.js` summary |
| Workflow end-to-end p95 | `workflow-load-test.js` summary |
| Max sustained req/s within SLO | The stage at which `http_req_duration` p95 crosses 2s |

## CI

`ci.yml` only runs `k6 inspect` to confirm the scripts parse. Full load tests are
not run per-PR: they need representative data, take minutes to hours, and produce
numbers that are only comparable on consistent hardware — a shared CI runner
gives neither. Run them on a staging host on a schedule, or before a release.
