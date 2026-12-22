# `infrastructure/`

Everything needed to build, deploy, observe, back up and load-test EKOS in
production. No application logic lives here.

```
infrastructure/
├── docker/                     production images + container entrypoints
├── nginx/                      edge proxy config (envsubst templates)
├── postgres/                   postgresql.conf tuning
├── redis/                      redis.conf tuning
├── monitoring/                 Prometheus, Alertmanager, Loki, Promtail, OTel, Grafana
├── backup/                     backup + restore scripts, crontab
├── scripts/                    deploy, rollback, health-check, secrets, config render
├── security/                   Gitleaks rules, Trivy ignore list
├── load-testing/               k6 scenarios
└── github-actions/             pointer to .github/workflows (see note)
```

---

## `docker/`

| File | Builds |
| --- | --- |
| `Dockerfile.api.prod` | Node API + worker. 4 stages: deps → build → prod-deps → runtime. Non-root, tini as PID 1, Prisma generated at build |
| `Dockerfile.web.prod` | Vite build → static assets served by an in-image nginx on 8080. No Node runtime in the final image |
| `Dockerfile.ai.prod` | Python service + Celery worker. Wheels built in a separate stage so no compiler ships to production |
| `Dockerfile.nginx.prod` | Edge proxy. Removes the stock `default.conf` and ships the config templates |
| `entrypoints/api-entrypoint.sh` | Waits for deps, runs `prisma migrate deploy` (never `dev`), execs the CMD |
| `entrypoints/ai-entrypoint.sh` | Waits for deps, runs `alembic upgrade head`, execs the CMD |
| `entrypoints/nginx-entrypoint.sh` | Generates a self-signed bootstrap certificate + DH params so nginx can start before ACME issuance |

Three build subtleties that are easy to reintroduce if these files are edited:

- The **build** stage installs `openssl` so `prisma generate` resolves the same
  engine target as the runtime stage. Without it Prisma fails at startup with
  `linux-musl` vs `linux-musl-openssl-3.0.x`.
- The **prod-deps** stage does *not* use `--ignore-scripts` and does install
  `python3 make g++`, because `bcrypt` is a native addon with no prebuilt musl
  binary.
- The runtime stage copies **both** `/app/node_modules` and
  `/app/apps/api/node_modules`. npm workspaces nest version-conflicting packages
  under the workspace, and this lockfile pins `axios@1.7.9` there.

## `nginx/`

```
nginx/
├── templates/                  rendered by the official image's envsubst hook
│   ├── nginx.conf.template     http block, log format, gzip, cache zones, rate-limit zones
│   ├── conf.d/upstreams.conf.template
│   ├── conf.d/ekos.conf.template     server blocks and routing
│   └── snippets/*.template     ssl, security-headers, proxy-params, real-ip, internal-only
└── web-static.conf             baked into the web image (not templated)
```

Rendered to `/etc/nginx/` with `NGINX_ENVSUBST_OUTPUT_DIR`, which preserves the
`conf.d/` and `snippets/` subdirectories. Every tunable is an environment
variable with a default declared in `Dockerfile.nginx.prod` — an undefined
variable is left as a literal `${VAR}` and nginx then fails to parse.

## `monitoring/`

| Path | Contents |
| --- | --- |
| `prometheus/prometheus.yml` | 15 scrape jobs; `dns_sd_configs` so replicas are discovered automatically |
| `prometheus/rules/alert.rules.yml` | 50 alerts across 8 groups, each with a runbook anchor |
| `prometheus/rules/recording.rules.yml` | 26 rules so dashboards and alerts read the *same* series |
| `alertmanager/alertmanager.yml.template` | Routing + 6 inhibition rules. Templated because Alertmanager does not expand env vars |
| `alertmanager/templates/ekos.tmpl` | Slack/email notification bodies |
| `loki/loki-config.yml` | Single-binary, TSDB v13, retention and ingestion limits |
| `promtail/promtail-config.yml` | Docker SD, per-service log parsing, multiline traceback stitching, log-derived metrics |
| `otel/otel-collector-config.yaml` | Tail sampling, PII/prompt redaction, span→metrics |
| `blackbox/blackbox.yml` | HTTP, TLS-expiry, TCP, Redis PING probe modules |
| `grafana/provisioning/` | Datasources (fixed UIDs) and dashboard provider |
| `grafana/dashboards/*.json` | 5 dashboards, provisioned read-only |
| `generated/` | **git-ignored.** Rendered Alertmanager config + secret files |

Which components expand environment variables natively: Loki and Promtail with
`-config.expand-env=true`, the OTel collector with `${env:VAR}`, Grafana with
`$VAR`. Prometheus and Alertmanager do **not** — hence
`scripts/render-monitoring-config.sh`.

## `backup/` and `scripts/`

| Script | Purpose |
| --- | --- |
| `backup/backup-all.sh` | Orchestrates all four components into one timestamped directory. Postgres first; a Postgres failure aborts, anything else warns and continues |
| `backup/backup-{postgres,neo4j,chromadb,config}.sh` | Individual components; each verifies its own artefact before declaring success |
| `backup/restore-{postgres,neo4j,chromadb,config}.sh` | Restores; each takes a safety copy of current state first |
| `backup/backup-common.sh` | Shared library: tiering, checksums, encryption, manifest, retention, S3 |
| `backup/crontab` | Nightly full, mid-day Postgres, **weekly restore drill** |
| `scripts/deploy.sh` | Preflight → backup → migrate → roll → verify → auto-rollback |
| `scripts/rollback.sh` | Code-only by default; `--with-database` is opt-in and destructive |
| `scripts/health-check.sh` | Exit code is the contract; `deploy.sh` rolls back on non-zero |
| `scripts/generate-secrets.sh` | `openssl rand` into `.env.production`; preserves existing values unless `--force` |
| `scripts/render-monitoring-config.sh` | envsubst + secret files + `promtool`/`amtool` validation |

## `security/`

- `gitleaks.toml` — extends the default ruleset with SambaNova keys, JWT secrets,
  datastore passwords, connection strings and webhook URLs. Allowlists are narrow
  on purpose; a broad one is how secret scanning quietly stops working.
- `.trivyignore` — every entry states *why*, so an ignore is not
  indistinguishable from a hidden risk. No CVE IDs are listed: a fixable CVE
  should be fixed.

## `load-testing/`

Four k6 scenarios (API, search/RAG, workflow queue, spike/soak) plus a shared
helper library. See its [README](./load-testing/README.md) — the interpretation
tables there are the useful part.

## `github-actions/`

The workflows live in `.github/workflows/` because GitHub only executes them from
there. See [`github-actions/README.md`](./github-actions/README.md) for the
rationale and the required repository secrets and environments.

---

## Validating changes locally

```bash
# Compose
docker compose -f docker-compose.prod.yml --env-file .env.production config -q
docker compose -f docker-compose.monitoring.yml --env-file .env.production config -q

# Prometheus rules and config
docker run --rm -v "$PWD/infrastructure/monitoring/prometheus:/cfg:ro" \
  --entrypoint promtool prom/prometheus:v2.55.1 \
  check rules /cfg/rules/alert.rules.yml /cfg/rules/recording.rules.yml

docker run --rm -v "$PWD/infrastructure/monitoring/prometheus:/cfg:ro" \
  -v "$PWD/infrastructure/monitoring/prometheus/rules:/etc/prometheus/rules:ro" \
  --entrypoint promtool prom/prometheus:v2.55.1 check config /cfg/prometheus.yml

# Edge nginx (upstreams pointed at loopback so startup resolution succeeds)
docker build -f infrastructure/docker/Dockerfile.nginx.prod -t ekos-nginx:test .
docker run --rm --entrypoint /bin/sh \
  -e PRIMARY_DOMAIN=test.local -e API_UPSTREAM=127.0.0.1:4000 \
  -e AI_UPSTREAM=127.0.0.1:8000 -e WEB_UPSTREAM=127.0.0.1:8080 \
  -e GRAFANA_UPSTREAM=127.0.0.1:3000 \
  ekos-nginx:test -c '/docker-entrypoint.sh nginx -t'

# Shell scripts
shellcheck -e SC1091 -S warning infrastructure/**/*.sh

# k6 scripts
docker run --rm -v "$PWD/infrastructure/load-testing/k6:/s:ro" \
  grafana/k6 inspect /s/api-load-test.js
```

`ci.yml`'s `validate-infra` job runs all of the above on every pull request.
