"""Run with the AI virtualenv. All database and storage writes use a temporary directory."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile


def run():
    import asyncio
    import time
    import jwt
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from unittest.mock import patch
    from kombu.serialization import dumps
    from api.main import app
    from utils import settings
    from models import init_db, ProcessingStatus, Document
    from models.database import SessionLocal
    from workers.celery_app import celery_app
    from workers.document_tasks import process_document_task
    from secrets import token_hex
    from rag.search.vector_search import vector_search

    init_db()
    settings.secret_key = token_hex(32)
    client = TestClient(app)
    route = "/api/v1/documents/upload"
    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)
    with SessionLocal() as db:
        for table in ("users", "organizations"):
            db.execute(text(f'CREATE TABLE {table} (id TEXT, "isActive" BOOLEAN, "deletedAt" TEXT)'))
        db.execute(text('CREATE TABLE user_organizations ("userId" TEXT, "organizationId" TEXT, "isActive" BOOLEAN, "deletedAt" TEXT)'))
        for org, subject in [("org-test-a", "orange trees"), ("org-test-b", "apple trees")]:
            payload = ("Synthetic probe. The " + subject + " bloom in March. ") * 140
            user = "user-" + org
            db.execute(text("INSERT INTO users VALUES (:id, true, NULL)"), {"id": user})
            db.execute(text("INSERT INTO organizations VALUES (:id, true, NULL)"), {"id": org})
            db.execute(text("INSERT INTO user_organizations VALUES (:user, :org, true, NULL)"), {"user": user, "org": org})
            db.commit()
            token = jwt.encode({"userId": user, "exp": int(time.time()) + 120}, settings.secret_key)
            headers = {"Authorization": "Bearer " + token, "x-organization-id": org}
            files = {"file": ("probe.txt", payload.encode(), "text/plain")}
            denied = client.post(route, headers={**headers, "x-organization-id": "other"}, files=files)
            assert denied.status_code == 403, denied.text
            with patch.object(process_document_task, "delay") as enqueue:
                enqueue.return_value.id = "local"
                response = client.post(route, headers=headers, files=files)
                assert response.status_code == 200, response.text
                doc = db.get(Document, response.json()["document_id"])
                enqueue.assert_called_once_with(doc.id)
            output = process_document_task.apply(args=[doc.id], throw=True).get()
            dumps(output, serializer="json")
            db.refresh(doc)
            assert doc.processing_status == ProcessingStatus.COMPLETED
            assert doc.total_chunks == doc.embedded_chunks > 0
            results = asyncio.run(vector_search.search(org, "orange trees", top_k=1))
            assert results and results[0].document_id == doc.id
            assert subject in results[0].chunk_text
    print("Two-tenant ingestion and vector retrieval passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--isolated"] and os.environ.get("EKOS_TRIAL") == os.getcwd():
        run()
    else:
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, EKOS_TRIAL=root, DATABASE_URL="sqlite:///trial.db",
                       ENVIRONMENT="test", STORAGE_PATH="./storage/documents",
                       REDIS_URL="redis://127.0.0.1:1/0", CELERY_BROKER_URL="memory://",
                       CELERY_RESULT_BACKEND="cache+memory://", CHROMA_HOST="localhost",
                       CHROMA_PORT="8001", CHROMA_PERSIST_DIRECTORY="./storage/chroma",
                       BM25_INDEX_CACHE_DIR="./storage/bm25_cache", OTEL_ENABLED="false",
                       ANONYMIZED_TELEMETRY="False", HF_HUB_DISABLE_TELEMETRY="1")
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "--isolated"],
                           env=env, cwd=root, check=True)
