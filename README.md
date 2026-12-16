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
cd apps/ai
python -m pytest
python check_pipeline.py
~~~

The pipeline check creates two synthetic organizations and temporary storage. It runs Celery tasks in process using the real embedding model. The model downloads on first use.

Use dedicated temporary databases, queues and storage for integration tests. Graph fixtures modify test data. Keep live credentials out of the test shell. The configured pytest suite lives under apps/ai/tests. Standalone diagnostic scripts can issue live requests and are outside this suite. Four shared JS packages have placeholder test commands.

Development Compose takes generated service secrets through --env-file. Use the production file for a release. Do not connect development containers to production data.
