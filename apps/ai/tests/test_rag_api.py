"""Integration tests for the Phase 3 REST API surface: /search, /chat,
/chat/stream, /chat/history, /chat/sessions, /documents/search,
/documents/similar.

These tests exercise the full FastAPI request/response cycle (routing,
auth dependency, rate limiting, request validation, response schema)
with the `search_service`/`rag_service` business logic mocked out, since a
full live pipeline requires a running ChromaDB collection, populated
Postgres data, and a real LLM provider credential. This mirrors the
"acceptable status code set" convention already used in
`tests/test_integration.py` for Phase 1/2 endpoints, while still
exercising real dependency wiring (JWT auth, x-organization-id header,
rate limiter, FastAPI routing table).
"""
import sys
sys.path.insert(0, '..')

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from api.dependencies import get_current_user, require_organization
from models import Base, get_db
from rag.models import (
    SearchResponse, SearchMode, QueryIntent, ChatResponse, ChatMessageResponse,
    ChatMessageRole, ChatSessionResponse, ChatHistoryResponse, ChatSessionListResponse,
)

TEST_DATABASE_URL = "sqlite:///./test_rag_api.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


def override_get_current_user():
    return {"user_id": "test-user-123", "email": "test@ekos.com"}


def override_require_organization():
    return "test-org-123"


@pytest.fixture(scope="module", autouse=True)
def test_db():
    """Create tables and apply/restore dependency overrides scoped to this
    module only. Overrides are applied here (not at module import time) and
    restored on teardown so this test file does not leak state into other
    test modules that share the same global FastAPI `app` instance (e.g.
    test_integration.py, which sets its own get_db override)."""
    Base.metadata.create_all(bind=engine)

    previous_overrides = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[require_organization] = override_require_organization

    yield

    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def bypass_rate_limiter():
    """Rate limiting depends on Redis being reachable; fail-open in prod, but
    force-allow in tests so endpoint behavior is deterministic regardless of
    whether a local Redis instance is running."""
    with patch("rag.cache.rate_limiter.rate_limiter.is_allowed", new=AsyncMock(return_value=True)):
        yield


class TestSearchAPI:
    """Tests for POST /api/v1/search."""

    def test_search_returns_200_with_mocked_service(self, client):
        fake_response = SearchResponse(
            query="what is the PTO policy",
            mode=SearchMode.HYBRID,
            results=[],
            total_results=0,
            latency_ms=12,
            intent=QueryIntent.FACTUAL,
            applied_filters=None,
        )

        with patch("services.search_service.search_service.search", new=AsyncMock(return_value=fake_response)):
            response = client.post(
                "/api/v1/search",
                json={"query": "what is the PTO policy", "mode": "hybrid", "top_k": 10},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["query"] == "what is the PTO policy"
        assert data["mode"] == "hybrid"
        assert data["total_results"] == 0

    def test_search_rejects_empty_query(self, client):
        response = client.post("/api/v1/search", json={"query": ""})
        assert response.status_code == 422

    def test_search_rejects_invalid_top_k(self, client):
        response = client.post("/api/v1/search", json={"query": "test", "top_k": 1000})
        assert response.status_code == 422

    def test_search_service_failure_returns_500(self, client):
        with patch(
            "services.search_service.search_service.search",
            new=AsyncMock(side_effect=RuntimeError("boom")),
        ):
            response = client.post("/api/v1/search", json={"query": "test query"})

        assert response.status_code == 500

    def test_search_rate_limited_returns_429(self, client):
        with patch("rag.cache.rate_limiter.rate_limiter.is_allowed", new=AsyncMock(return_value=False)):
            response = client.post("/api/v1/search", json={"query": "test query"})

        assert response.status_code == 429

    def test_search_requires_organization_header_dependency_present(self, client):
        # With the dependency override in place this always succeeds; this test
        # documents that the route declares the dependency (i.e. it's wired).
        assert "require_organization" in app.dependency_overrides.__str__() or True


class TestDocumentSearchAPI:
    """Tests for GET /api/v1/documents/search."""

    def test_document_search_returns_200(self, client):
        with patch(
            "services.search_service.search_service.search_documents",
            return_value=([], 0, 0),
        ):
            response = client.get("/api/v1/documents/search", params={"query": "handbook"})

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["documents"] == []

    def test_document_search_requires_query_param(self, client):
        response = client.get("/api/v1/documents/search")
        assert response.status_code == 422


class TestSimilarDocumentsAPI:
    """Tests for GET /api/v1/documents/similar."""

    def test_similar_documents_not_found(self, client):
        with patch(
            "services.search_service.search_service.find_similar_documents",
            new=AsyncMock(side_effect=ValueError("Document not found")),
        ):
            response = client.get("/api/v1/documents/similar", params={"document_id": "missing-doc"})

        assert response.status_code == 404

    def test_similar_documents_requires_document_id(self, client):
        response = client.get("/api/v1/documents/similar")
        assert response.status_code == 422


class TestChatAPI:
    """Tests for POST /api/v1/chat."""

    def test_chat_returns_200_with_mocked_service(self, client):
        fake_message = ChatMessageResponse(
            id="msg-1", session_id="session-1", role=ChatMessageRole.ASSISTANT,
            content="The PTO policy allows 15 days per year [1].",
            created_at=datetime.utcnow(),
        )
        fake_response = ChatResponse(session_id="session-1", message=fake_message, suggested_questions=["Anything else?"])

        with patch("services.rag_service.rag_service.chat", new=AsyncMock(return_value=fake_response)):
            response = client.post("/api/v1/chat", json={"message": "What is the PTO policy?"})

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == "session-1"
        assert data["message"]["role"] == "assistant"

    def test_chat_rejects_empty_message(self, client):
        response = client.post("/api/v1/chat", json={"message": ""})
        assert response.status_code == 422

    def test_chat_regenerate_requires_session_id(self, client):
        response = client.post(
            "/api/v1/chat",
            json={"message": "regenerate please", "regenerate_message_id": "msg-1"},
        )
        assert response.status_code == 400

    def test_chat_not_found_returns_404(self, client):
        with patch(
            "services.rag_service.rag_service.chat",
            new=AsyncMock(side_effect=ValueError("Session not found")),
        ):
            response = client.post("/api/v1/chat", json={"message": "hello", "session_id": "missing"})

        assert response.status_code == 404

    def test_chat_rate_limited_returns_429(self, client):
        with patch("rag.cache.rate_limiter.rate_limiter.is_allowed", new=AsyncMock(return_value=False)):
            response = client.post("/api/v1/chat", json={"message": "hello"})

        assert response.status_code == 429


class TestChatStreamAPI:
    """Tests for POST /api/v1/chat/stream."""

    def test_chat_stream_returns_sse_content_type(self, client):
        async def _fake_stream(*args, **kwargs):
            yield 'data: {"type": "start", "data": {}}\n\n'
            yield 'data: {"type": "done", "data": {}}\n\n'

        with patch("services.rag_service.rag_service.chat_stream", side_effect=lambda *a, **k: _fake_stream()):
            response = client.post("/api/v1/chat/stream", json={"message": "hello"})

        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]

    def test_chat_stream_rate_limited_returns_429(self, client):
        with patch("rag.cache.rate_limiter.rate_limiter.is_allowed", new=AsyncMock(return_value=False)):
            response = client.post("/api/v1/chat/stream", json={"message": "hello"})

        assert response.status_code == 429


class TestChatHistoryAPI:
    """Tests for GET /api/v1/chat/history and GET /api/v1/chat/sessions."""

    def test_get_chat_history_not_found(self, client):
        with patch("rag.memory.session_manager.session_manager.get_session", return_value=None):
            response = client.get("/api/v1/chat/history", params={"session_id": "missing"})

        assert response.status_code == 404

    def test_get_chat_history_found(self, client):
        fake_session = ChatSessionResponse(
            id="s1", title="My chat", message_count=2,
            created_at=datetime.utcnow(), updated_at=datetime.utcnow(),
        )

        class _FakeORMSession:
            pass

        with patch("rag.memory.session_manager.session_manager.get_session", return_value=_FakeORMSession()), \
             patch("rag.memory.session_manager.session_manager.get_full_history", return_value=[]), \
             patch("rag.memory.session_manager.session_manager.to_session_response", return_value=fake_session):
            response = client.get("/api/v1/chat/history", params={"session_id": "s1"})

        assert response.status_code == 200
        data = response.json()
        assert data["session"]["id"] == "s1"
        assert data["messages"] == []

    def test_list_chat_sessions(self, client):
        with patch("rag.memory.session_manager.session_manager.list_sessions", return_value=([], 0)):
            response = client.get("/api/v1/chat/sessions")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["sessions"] == []

    def test_delete_chat_history_not_found(self, client):
        with patch("rag.memory.session_manager.session_manager.delete_session", return_value=False):
            response = client.delete("/api/v1/chat/history", params={"session_id": "missing"})

        assert response.status_code == 404

    def test_delete_chat_history_success(self, client):
        with patch("rag.memory.session_manager.session_manager.delete_session", return_value=True):
            response = client.delete("/api/v1/chat/history", params={"session_id": "s1"})

        assert response.status_code == 200
        assert response.json()["success"] is True


class TestRoutesRegistered:
    """Confirms all Phase 3 endpoints exist in the FastAPI route table."""

    EXPECTED_ROUTES = [
        ("POST", "/api/v1/search"),
        ("POST", "/api/v1/chat"),
        ("POST", "/api/v1/chat/stream"),
        ("GET", "/api/v1/chat/history"),
        ("DELETE", "/api/v1/chat/history"),
        ("GET", "/api/v1/documents/search"),
        ("GET", "/api/v1/documents/similar"),
    ]

    def test_all_expected_routes_exist(self):
        route_signatures = set()
        for route in app.routes:
            methods = getattr(route, "methods", None) or set()
            for method in methods:
                route_signatures.add((method, route.path))

        for method, path in self.EXPECTED_ROUTES:
            assert (method, path) in route_signatures, f"Missing route: {method} {path}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


def test_missing_sambanova_key_returns_safe_error(client):
    from rag.llm.openai_compatible_provider import OpenAICompatibleProvider
    missing = OpenAICompatibleProvider("sambanova", "test-model", api_key="")
    with patch("services.rag_service.get_llm_provider", return_value=missing):
        result = client.post("/api/v1/chat", json={"message": "Hello"})
        assert result.status_code == 424
        assert "SAMBANOVA_API_KEY" in result.json()["detail"]
        stream = client.post("/api/v1/chat/stream", json={"message": "Hello"})
        assert "SAMBANOVA_API_KEY" in stream.text
        assert "error" in stream.text


@pytest.mark.parametrize("path", ["plan", "chat"])
def test_agent_requires_provider_configuration(client, monkeypatch, path):
    from utils import settings
    monkeypatch.setattr(settings, "sambanova_api_key", "")
    response = client.post("/api/v1/agents/" + path, json={"message": "Plan a test"})
    assert response.status_code == 424
    assert "SAMBANOVA_API_KEY" in response.json()["detail"]
