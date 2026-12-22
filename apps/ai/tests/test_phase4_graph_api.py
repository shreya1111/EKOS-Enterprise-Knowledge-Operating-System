"""Integration tests for the Phase 4 Knowledge Graph REST API surface:
/graph/build, /graph/search, /graph/node/:id, /graph/path, /graph/neighbors,
/graph/subgraph, /graph/dependencies, /graph/stats.

Follows the exact conventions of `tests/test_rag_api.py`: per-file sqlite
engine, dependency overrides scoped to this module via an autouse fixture
that saves/restores `app.dependency_overrides`, rate limiter mocked to
always allow.

These tests exercise the REAL Neo4j graph database (not mocked) since graph
read/write/traversal operations are the core new capability of Phase 4 and
mocking them away would not actually validate the Cypher queries. The LLM
provider IS mocked at the entity/relationship extractor boundary (same
pattern as `test_rag_api.py` mocking `services.search_service.search`),
since these are API-contract/graph-correctness tests, not LLM-quality tests
-- avoiding real LLM calls also keeps this suite fast and independent of
provider rate limits. A separate manual end-to-end verification (real
SambaNova + real Neo4j extraction) was performed during development; see
`sambanova_streaming_fix_report.md`-style verification is not duplicated
here since pytest should not depend on live external API quotas.

A dedicated test organization id is used so its data is isolated from other
tests/organizations; graph data is intentionally NOT deleted between runs
(all assertions use ">=" rather than exact counts) to avoid touching the
shared async Neo4j driver from outside the TestClient's own event loop (see
note below).

IMPORTANT: `TestClient` only runs FastAPI's `lifespan` (which calls
`init_graph_db()`/connects the async Neo4j driver) when used as a context
manager (`with TestClient(app) as client:`). Do NOT create a second,
independent asyncio event loop in this file to talk to `neo4j_connection`
directly (e.g. for pre-test availability checks or cleanup) -- the driver is
a process-wide singleton, and binding it to two different event loops
produces "Future attached to a different loop" errors on every subsequent
query. If Neo4j is unreachable, tests fail with clear connection errors
(503 from the API) rather than being silently skipped.
"""
import sys
sys.path.insert(0, '..')

import pytest
from unittest.mock import AsyncMock, patch

from starlette.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from api.dependencies import get_current_user, require_organization
from models import Base, get_db

TEST_DATABASE_URL = "sqlite:///./test_phase4_graph_api.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

TEST_ORG_ID = "test-org-phase4-graph-api"


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


def override_get_current_user():
    return {"user_id": "test-user-123", "email": "test@ekos.com"}


def override_require_organization():
    return TEST_ORG_ID


@pytest.fixture(scope="module", autouse=True)
def test_db():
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
    """Enter TestClient as a context manager so FastAPI's lifespan (which
    connects the Neo4j async driver) runs against the SAME event loop
    TestClient uses to dispatch requests."""
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def bypass_rate_limiter():
    with patch("rag.cache.rate_limiter.rate_limiter.is_allowed", new=AsyncMock(return_value=True)):
        yield


def _fake_entities_and_relationships(texts_to_entities: dict):
    """
    Build patches for `entity_extractor.extract` / `relationship_extractor.extract`
    that return deterministic entities/relationships based on which known
    substring appears in the input text, so each test controls exactly what
    graph data gets built without depending on a live, rate-limited LLM.
    """
    from graph.models import ExtractedEntity, ExtractedRelationship
    from graph.schema import NodeLabel, RelationshipType
    from graph.graph_builder.normalization import normalize_name

    async def fake_extract_entities(self, text, provider_name=None):
        for marker, entities in texts_to_entities.items():
            if marker in text:
                return [
                    ExtractedEntity(name=name, label=label, normalized_name=normalize_name(name), confidence=0.9)
                    for name, label in entities
                ]
        return []

    async def fake_extract_relationships(self, text, entities, provider_name=None):
        if len(entities) < 2:
            return []
        # Chain consecutive entities. Uses DEPENDS_ON when the text mentions
        # "depends on" (so dependency_traversal tests have real edges to
        # find), otherwise RELATED_TO, for deterministic simple test data.
        rel_type = RelationshipType.DEPENDS_ON if "depends on" in text.lower() else RelationshipType.RELATED_TO
        rels = []
        for i in range(len(entities) - 1):
            rels.append(
                ExtractedRelationship(
                    source_name=entities[i].name, source_label=entities[i].label,
                    target_name=entities[i + 1].name, target_label=entities[i + 1].label,
                    type=rel_type, confidence=0.9,
                )
            )
        return rels

    return fake_extract_entities, fake_extract_relationships


@pytest.fixture
def mock_graph_extraction():
    """Autouse-able fixture that mocks LLM-based extraction with deterministic
    fixtures for the three entity sets used across this test module."""
    from graph.schema import NodeLabel

    texts_to_entities = {
        "Maria Lopez": [("Maria Lopez", NodeLabel.EMPLOYEE), ("Globex Inc", NodeLabel.ORGANIZATION), ("Initech", NodeLabel.VENDOR)],
        "Alex Kim": [("Alex Kim", NodeLabel.EMPLOYEE), ("Data Platform", NodeLabel.PROJECT), ("Ingestion API", NodeLabel.API)],
        "Isolation Test Person": [("Isolation Test Person", NodeLabel.EMPLOYEE), ("Isolation Test Corp", NodeLabel.ORGANIZATION)],
    }
    fake_extract_entities, fake_extract_relationships = _fake_entities_and_relationships(texts_to_entities)

    with patch("graph.entities.extractor.EntityExtractor.extract", new=fake_extract_entities), \
         patch("graph.relationships.extractor.RelationshipExtractor.extract", new=fake_extract_relationships):
        yield


class TestGraphBuildAndSearch:
    """End-to-end: build graph from text, then search/read it back through the API."""

    def test_build_then_search_and_read(self, client, mock_graph_extraction):
        build_response = client.post(
            "/api/v1/graph/build",
            json={
                "document_id": "test-doc-api-1",
                "texts": [
                    "Maria Lopez is the VP of Finance at Globex Inc. She approved the Q3 Vendor Contract with Initech."
                ],
            },
        )
        assert build_response.status_code == 200
        build_data = build_response.json()
        # Nodes may be created OR merged depending on whether a prior test
        # run already wrote this entity under TEST_ORG_ID (graph data is
        # intentionally not deleted between runs -- see module docstring).
        assert build_data["nodes_created"] + build_data["nodes_merged"] >= 2
        assert build_data["entities_extracted"] >= 2

        search_response = client.get("/api/v1/graph/search", params={"query": "Maria"})
        assert search_response.status_code == 200
        search_data = search_response.json()
        assert search_data["total"] >= 1
        node_id = search_data["nodes"][0]["id"]

        node_response = client.get(f"/api/v1/graph/node/{node_id}")
        assert node_response.status_code == 200
        assert node_response.json()["organization_id"] == TEST_ORG_ID

        lookup_response = client.get(f"/api/v1/graph/node/{node_id}/lookup")
        assert lookup_response.status_code == 200
        assert lookup_response.json()["node"]["id"] == node_id

        stats_response = client.get("/api/v1/graph/stats")
        assert stats_response.status_code == 200
        assert stats_response.json()["total_nodes"] >= 2

    def test_search_rejects_empty_query(self, client):
        response = client.get("/api/v1/graph/search", params={"query": ""})
        assert response.status_code == 422

    def test_build_rejects_empty_texts(self, client):
        response = client.post("/api/v1/graph/build", json={"texts": []})
        assert response.status_code == 422


class TestGraphPathAndNeighbors:
    """Tests for /graph/path, /graph/neighbors, /graph/subgraph, /graph/dependencies."""

    def test_neighborhood_and_path(self, client, mock_graph_extraction):
        build_response = client.post(
            "/api/v1/graph/build",
            json={
                "texts": [
                    "Alex Kim manages the Data Platform project. The Data Platform project depends on the Ingestion API."
                ],
            },
        )
        assert build_response.status_code == 200

        search_response = client.get("/api/v1/graph/search", params={"query": "Alex Kim"})
        alex_id = search_response.json()["nodes"][0]["id"]

        search_response2 = client.get("/api/v1/graph/search", params={"query": "Data Platform"})
        project_id = search_response2.json()["nodes"][0]["id"]

        neighbors_response = client.get("/api/v1/graph/neighbors", params={"node_id": alex_id, "hops": 1})
        assert neighbors_response.status_code == 200
        assert len(neighbors_response.json()["nodes"]) >= 1

        path_response = client.get("/api/v1/graph/path", params={"source_id": alex_id, "target_id": project_id})
        assert path_response.status_code == 200
        assert path_response.json()["length"] >= 1

        subgraph_response = client.get("/api/v1/graph/subgraph", params={"node_ids": f"{alex_id},{project_id}", "hops": 1})
        assert subgraph_response.status_code == 200

        deps_response = client.get("/api/v1/graph/dependencies", params={"node_id": project_id})
        assert deps_response.status_code == 200
        assert deps_response.json()["total"] >= 1

    def test_path_not_found_returns_404(self, client):
        response = client.get(
            "/api/v1/graph/path",
            params={"source_id": "nonexistent-a", "target_id": "nonexistent-b"},
        )
        assert response.status_code == 404

    def test_subgraph_rejects_empty_node_ids(self, client):
        response = client.get("/api/v1/graph/subgraph", params={"node_ids": ""})
        assert response.status_code == 400


class TestGraphOrganizationIsolation:
    """Verifies graph reads/writes are scoped to organization_id and cannot leak across tenants."""

    def test_node_not_visible_to_different_organization(self, client, mock_graph_extraction):
        build_response = client.post(
            "/api/v1/graph/build",
            json={"texts": ["Isolation Test Person works at Isolation Test Corp."]},
        )
        assert build_response.status_code == 200

        search_response = client.get("/api/v1/graph/search", params={"query": "Isolation Test Person"})
        assert search_response.status_code == 200
        nodes = search_response.json()["nodes"]
        assert len(nodes) >= 1
        node_id = nodes[0]["id"]

        # Override organization to a different tenant and confirm the node is NOT visible.
        app.dependency_overrides[require_organization] = lambda: "different-org-should-not-see-this"
        try:
            other_org_response = client.get(f"/api/v1/graph/node/{node_id}")
            assert other_org_response.status_code == 404
        finally:
            app.dependency_overrides[require_organization] = override_require_organization


class TestRoutesRegistered:
    """Confirms all Phase 4 graph endpoints exist in the FastAPI route table."""

    EXPECTED_ROUTES = [
        ("POST", "/api/v1/graph/build"),
        ("POST", "/api/v1/graph/update"),
        ("GET", "/api/v1/graph/node/{node_id}"),
        ("GET", "/api/v1/graph/search"),
        ("GET", "/api/v1/graph/path"),
        ("GET", "/api/v1/graph/neighbors"),
        ("GET", "/api/v1/graph/subgraph"),
        ("GET", "/api/v1/graph/stats"),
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
