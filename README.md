# EKOS

Enterprise Knowledge Operating System combines a React workspace with an Express API, document processing, retrieval, graph search and workflow automation.

**Release status** — Candidate under verification. Read [the audit](READINESS_REPORT.md) and complete [the release checklist](PRODUCTION_CHECKLIST.md) before allowing real users. Historical phase reports describe earlier snapshots.

## Start here

- [Deployment and recovery](DEPLOYMENT.md)
- [Environment variables](ENVIRONMENT_VARIABLES.md)
- [Docker topology and diagnostics](DOCKER_SETUP.md)
- [Earlier development overview](docs/legacy-overview.md)

## Local checks

Use Node 24, npm, Python 3.11 and a disposable test environment. Run from the repository root in Bash.

~~~bash
npm ci
npm run db:generate -w @ekos/api
npm run build
npm test
npm run lint
python3 infrastructure/scripts/preflight.py --template
python3.11 -m venv apps/ai/.venv
source apps/ai/.venv/bin/activate
pip install -r apps/ai/requirements.txt
python tests/release/run.py
~~~

The runner requires Docker Compose v2 and free loopback ports 15432, 16379 and 17687. It starts temporary PostgreSQL, Redis and Neo4j containers, runs migrations twice, checks two synthetic organizations through Express and FastAPI, then runs pytest and removes the test project. The Celery worker uses a real Redis broker. Allow space for the embedding model download on first use. Generation is mocked. Use a clean checkout without local .env files. See [the report](READINESS_REPORT.md) for image checks.

Use dedicated temporary databases, queues and storage for integration tests. Graph fixtures modify test data. Keep live credentials out of the test shell. The configured pytest suite lives under apps/ai/tests. Standalone diagnostic scripts can issue live requests and are outside this suite. Four shared JS packages have placeholder test commands.

Development Compose takes generated service secrets through --env-file. Use the production file for a release. Do not connect development containers to production data.
