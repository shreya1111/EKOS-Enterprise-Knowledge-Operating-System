# Docker setup

Use a Linux host with Docker Engine, Compose v2, Git, Bash, OpenSSL and Python 3. Run these non-starting checks at the root.

~~~bash
docker version
docker compose version
python3 infrastructure/scripts/preflight.py --template
docker compose --env-file .env.production.example -f docker-compose.prod.yml config --quiet
docker compose --env-file .env.production.example -f docker-compose.monitoring.yml config --quiet
docker compose --env-file .env.production.example -f docker-compose.yml config --quiet
~~~

The production Compose file uses infrastructure/docker/Dockerfile.*.prod. The three files under docker/ are development images. The gateway exposes ports 80 and 443. Keep database, queue, worker, model and application ports private.

| Service | Internal endpoint or function |
|---|---|
| nginx, web | Edge TLS and static SPA on web:8080 |
| api, api-worker | Express on api:4000 and BullMQ worker operations on 4001. Reports share ekos_api_storage. |
| ai, ai-worker | FastAPI on ai:8000 and Celery. Documents, model cache and local indexes share ekos_ai_storage mounted at /var/lib/ekos-ai. |
| postgres | postgres:5432, ekos_postgres_data. Prisma migrations and role bootstrap precede Alembic and initialization of legacy document tables. |
| redis | redis:6379, ekos_redis_data. DB 0 for cache, 1 and 2 for Celery, 3 for BullMQ. AOF and noeviction protect queued data. |
| neo4j | bolt://neo4j:7687, ekos_neo4j_data |
| chromadb | chromadb:8000, ekos_chromadb_data. The server index is separate from previous embedded indexes. Reindex original documents and compare tenant counts before cutover. |

Use the dc function in DEPLOYMENT.md. Check dc ps -a and dc logs --tail=100 SERVICE. Redact logs before sharing. If the API is unhealthy, check Postgres, Redis and migrations first. For AI failures inspect Neo4j, Chroma authentication, model availability and worker registration. A degraded readiness report can still return HTTP 200. Inspect its JSON. Automatic restart after process exit does not guarantee recovery from an unhealthy running process.

Do not run compose down -v on retained data. Explicit volume names and container names require an isolated Docker host for restore drills. Review memory limits and disk space for model weights and build layers. Optional monitoring and OCR need independent setup and verification.
