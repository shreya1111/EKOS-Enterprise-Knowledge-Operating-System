"""Disposable local release tests. Run with the AI virtualenv after npm build."""
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AI = ROOT / "apps" / "ai"


def main():
    if not (ROOT / "apps/api/dist/server.js").exists():
        raise SystemExit("Build the API first")
    password = secrets.token_hex(24)
    access = secrets.token_hex(32)
    with tempfile.TemporaryDirectory() as work:
        env = dict(os.environ, NODE_ENV="test", ENVIRONMENT="test", SAMBANOVA_API_KEY="",
                   PGPASSWORD=password, JWT_SECRET=access, SECRET_KEY=access,
                   JWT_REFRESH_SECRET=secrets.token_hex(32), NEO4J_PASSWORD=secrets.token_hex(24),
                   NEO4J_URI="bolt://127.0.0.1:17687", NEO4J_USER="neo4j", NEO4J_DATABASE="neo4j",
                   DATABASE_URL=f"postgresql://ekos_test:{password}@127.0.0.1:15432/ekos_release",
                   REDIS_URL="redis://127.0.0.1:16379/0", CELERY_BROKER_URL="redis://127.0.0.1:16379/1",
                   CELERY_RESULT_BACKEND="redis://127.0.0.1:16379/2", BULLMQ_REDIS_URL="redis://127.0.0.1:16379/3",
                   CHROMA_HOST="localhost", CHROMA_PORT="8001", CHROMA_PERSIST_DIRECTORY=work + "/vectors",
                   STORAGE_PATH=work + "/documents", BM25_INDEX_CACHE_DIR=work + "/bm25",
                   STORAGE_TYPE="local", ANONYMIZED_TELEMETRY="False", OTEL_ENABLED="false",
                   TEST_PYTHON=sys.executable, PYTHONUTF8="1", OMP_NUM_THREADS="2")
        def run(*args, cwd=ROOT):
            subprocess.run(args, cwd=cwd, env=env, check=True)

        project = "ekos-check-" + secrets.token_hex(6)
        compose = ["docker", "compose", "-p", project, "-f", "docker-compose.test.yml"]
        prisma = ["node", "node_modules/prisma/build/index.js", "migrate"]
        try:
            run(*compose, "up", "-d", "--wait", "--wait-timeout", "240")
            # Never import FastAPI before the migration owners have run.
            for _ in range(2):
                run(*prisma, "deploy", "--schema", "apps/api/prisma/schema.prisma")
                run("node", "node_modules/tsx/dist/cli.mjs", "apps/api/prisma/seed.ts", "--roles-only")
                run(sys.executable, "-m", "alembic", "upgrade", "head", cwd=AI)
                run(sys.executable, "-c", "from models import init_db; init_db()", cwd=AI)
            run(*prisma, "status", "--schema", "apps/api/prisma/schema.prisma")
            run(sys.executable, "-m", "alembic", "current", cwd=AI)
            run("node", "tests/release/node.cjs", "--pipeline")
            run(sys.executable, "-m", "pytest", "-q", "-rs", "--tb=short", cwd=AI)
        finally:
            run(*compose, "down", "--volumes")


if __name__ == "__main__":
    main()
