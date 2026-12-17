"""Use only with docker-compose.test.yml and synthetic identities on stdin."""
import os
import sys
import time
import json
from unittest.mock import patch
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path.cwd()))
assert urlparse(os.environ["DATABASE_URL"]).path == "/ekos_release"
assert urlparse(os.environ["DATABASE_URL"]).port == 15432
assert os.environ["CELERY_BROKER_URL"] == "redis://127.0.0.1:16379/1"
assert os.environ["CELERY_RESULT_BACKEND"] == "redis://127.0.0.1:16379/2"
from celery.contrib.testing.worker import start_worker
from workers.celery_app import celery_app
from fastapi.testclient import TestClient
from api.main import app
from rag.llm.base_provider import LLMResponse, LLMStreamChunk


class OfflineCompletion:
    model = "offline-contract"
    provider_name = "sambanova"

    def require_configured(self):
        pass

    async def generate(self, messages):
        return LLMResponse(content="Water weekly [1].", provider=self.provider_name, model=self.model)

    async def stream(self, messages):
        yield LLMStreamChunk(delta="Water ", accumulated_content="Water ")
        yield LLMStreamChunk(delta="weekly [1].", accumulated_content="Water weekly [1].")
        yield LLMStreamChunk(delta="", accumulated_content="Water weekly [1].", is_final=True)


def verify_rag(headers, doc_id):
    body = {"message": "What does the orchard policy require?"}
    with patch("services.rag_service.get_llm_provider", return_value=OfflineCompletion()):
        response = client.post("/api/v1/chat", json=body, headers=headers)
        assert response.status_code == 200, response.status_code
        message = response.json()["message"]
        assert message["citations"][0]["document_id"] == doc_id
        streamed = client.post("/api/v1/chat/stream", json=body, headers=headers)
        events = [json.loads(line[6:]) for line in streamed.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["type"] == "done" and not any(e["type"] == "error" for e in events)
        assert "".join(e["data"]["delta"] for e in events if e["type"] == "token") == message["content"]
        citations = next(e["data"]["citations"] for e in events if e["type"] == "citations")
        assert citations and all(c["document_id"] == doc_id for c in citations)
        print("PASS: real retrieval, mock generation, streamed tokens and scoped citations")

from models.database import SessionLocal
from models import Document, ProcessingStatus

assert not celery_app.conf.task_always_eager
people = json.load(sys.stdin)
client = TestClient(app)
with start_worker(celery_app, pool="solo", concurrency=1, perform_ping_check=False, shutdown_timeout=20):
    for index, person in enumerate(people):
        headers = {"Authorization": "Bearer " + person["token"], "x-organization-id": person["org"]}
        other = people[1-index]["org"]
        data = ("The orchard policy requires weekly watering of " + person["subject"] + ". ") * 140
        route = "/api/v1/documents/upload"
        files = {"file": ("policy.txt", data.encode(), "text/plain")}
        if index == 1:
            import fitz
            with fitz.open() as pdf:
                for _ in range(4):
                    page = pdf.new_page()
                    assert page.insert_textbox((40, 40, 550, 800), data[:1500], fontsize=11) >= 0
                files = {"file": ("policy.pdf", pdf.tobytes(), "application/pdf")}
            assert client.post(route, headers={"Authorization": "Bearer " + person["token"]}, files=files).status_code == 400
        assert client.post(route, headers={**headers, "x-organization-id": other}, files=files).status_code == 403
        response = client.post(route, headers=headers, files=files)
        assert response.status_code == 200, response.status_code
        doc_id = response.json()["document_id"]
        for _ in range(120):
            with SessionLocal() as db:
                doc = db.get(Document, doc_id)
                assert doc.processing_status != ProcessingStatus.FAILED, "document job failed"
                if doc.processing_status == ProcessingStatus.COMPLETED:
                    assert doc.total_chunks == doc.embedded_chunks > 0
                    break
            time.sleep(1)
        else:
            raise TimeoutError("Celery chain did not finish")
        print("PASS: authenticated upload, Redis/Celery chain, embeddings and indexing")
        response = client.post("/api/v1/search", headers=headers, json={"query":"orchard policy","top_k":3,"rerank":False})
        assert response.status_code == 200, response.status_code
        hits = response.json()["results"]
        assert hits and all(hit["document_id"] == doc_id for hit in hits)
        print("PASS: tenant-scoped HTTP search")
        verify_rag(headers, doc_id)
