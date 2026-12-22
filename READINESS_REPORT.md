# EKOS release readiness · 17 December 2026

**Hold public release.** This branch has local verification evidence. No application deployment, cloud resources, registry publication or merge into main occurred.

## Results

| Check | Evidence and limits |
| --- | --- |
| JavaScript | All six build tasks succeeded. Vitest passed 97 API tests and 2 web tests. Lint finished with 9 web warnings and no errors. Shared-package placeholder commands add no test coverage. |
| Python | 195 passed, 1 skipped, 17 warnings in 71.62 seconds. The only skip was the existing live SambaNova check in test_rag_e2e_real.py because credentials were absent. No failing tests were disabled. |
| Graph and agents | The original two phase 4 modules reproduced 4 failures, 12 setup errors and 4 passes. With a healthy Neo4j 5.24 fixture, 19 passed and one reviewer assertion failed. The node increments the revision count on rejection. Routing now allows that last requested revision and ends on a final answer. Empty summaries get a retry message. All 20 passed with real graph operations and mocked model output. Coverage includes graph build, search, neighborhood, path, cross-organization visibility and agent orchestration. |
| PostgreSQL 16 | Early table creation reproduced Prisma P3005 and duplicate-table errors. The clean runner applies both Prisma migrations, seeds roles, upgrades Alembic through 1d79a945602e and initializes remaining tables in that order. Repeating the sequence left Prisma up to date. This validates fresh installation and repeat execution. Upgrading a populated production database remains pending. |
| Queues | Reproduced a Redis client dependency conflict with Kombu and pinned redis-py 6.4.0. Real Redis 7 delivered BullMQ in-app notification work through to a PostgreSQL SENT row. A non-eager Celery solo worker consumed ingestion jobs for both tenants. No external notifications were sent. |
| Documents and RAG | A long sample exceeded the chunk validator limit because token thresholds were multiplied by four. The splitter now uses token units. Two synthetic tenants registered, logged in, rotated refresh tokens and rejected replay. Express identities authenticated FastAPI requests. Cross-tenant uploads returned 403. Each upload was embedded and indexed using BAAI/bge-large-en-v1.5 and embedded Chroma. Search results and citations referenced only the expected document in regular and streamed chat. Generated tokens came from a mock. |
| Provider | Independent mocked SDK tests cover generation, stream assembly and missing credentials without constructing a network client. Missing credentials previously allowed both agent endpoints to report HTTP 200. Chat, planning and agent chat now signal HTTP 424. SSE returns an error event. Health reports unavailable configuration. The setup message names SAMBANOVA_API_KEY. No key was supplied. **Live SambaNova remains pending by request.** |
| Web | A jsdom regression exposed a sidebar logout that only cleared local state. The UI now calls the logout API. Registration, organization selection, logout and login were exercised with mocked HTTP. Automatic approval review blocked the Chrome automation attempt. A complete real-browser workflow through the reverse proxy remains pending. |
| Containers | Built all four production Dockerfiles locally with Buildx. Worker roles share images. An offline AI import initially tried to fetch tokenizer data. The image now caches it during build. Offline checks cover FastAPI and Celery imports, API native bcrypt and Prisma client loading, seed file presence and both Nginx configuration tests. Nginx emitted nonfatal privilege and test certificate warnings. Used CPU dependencies and default Dockerfile options. Optional embedding model preload and a running production stack were not tested. |

## Reproduce locally

Use a clean standalone clone of deployment-readiness with no local secrets or application environment files. Follow [README](README.md#local-checks) to install dependencies, generate Prisma, build and run JS checks, then activate the Python 3.11 environment. With Docker Compose v2, Buildx and a Linux container engine, run from the repository root.

~~~bash
python tests/release/run.py
python tests/release/images.py
python infrastructure/scripts/preflight.py --template
python infrastructure/scripts/check-index.py
docker pull zricethezav/gitleaks:v8.24.3
python infrastructure/scripts/audit-history.py
~~~

The first command starts only disposable test dependencies bound to loopback. It generates temporary database passwords, clears the provider setting, runs the API pipeline and configured pytest suite, then tears down its randomly named Compose project and volumes. It requires free ports 15432, 16379 and 17687. Never point graph fixtures at a shared database. The image command writes local ekos-check tags. No production stack is started. The history command returns nonzero for Gitleaks findings, including the historical example below.

## History and sensitive files

Reviewed three remote branches and no tags. The baseline contained six reachable commits and 646 distinct blobs. A path and content review plus network-isolated Gitleaks 8.24.3 found the following.

- Commit 7cdaa3b included apps/api/logs/combined.log (1,532 bytes of request metadata) and an empty error.log. They were removed on the readiness line, but remain in history and on main. Treat historical request paths as potentially sensitive.
- Historical examples, local connection defaults and development seed credentials should be treated as public. Rotate any reused values before release. No confirmed live provider credential, private key, private dataset or uploaded document was identified in the reviewed history.
- Gitleaks flagged .env.production.example at bd67c0c line 309. Manual review found an empty CHROMA_AUTH_TOKEN assignment. The scanner still reports it. Backup path matches are maintenance scripts and a crontab.

Scanning cannot establish that every secret is absent. Unreachable objects, forks and external logs were outside scope. Coordinate any history rewrite separately with repository owners. No history was rewritten.

## Gates before opening access

1. Configure a provider key privately and rerun live model, streaming, citation accuracy, timeout and provider-error checks with approved synthetic data. Full production preflight requires this value.
2. Exercise a real browser with HTTPS, proxy routing, refresh and logout, RBAC changes and revocation across tenants. Test remote Chroma, OCR, PDFs and office files, workflows, scheduler, reports and enabled notification channels.
3. Validate upgrade and restore on a disposable copy, persistence after restarts, queue retries, worker shutdown, load and dependency/image vulnerability reviews. Address historical credential reuse and log exposure.
4. Use [DEPLOYMENT.md](DEPLOYMENT.md) and [PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md) for operator instructions. Record the remaining evidence before release.
