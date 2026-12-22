"""Real end-to-end verification tests for Phase 3 RAG & Search.

Unlike test_rag_search.py/test_rag_pipeline.py/test_rag_api.py (which use
pure logic checks or mocked services), these tests exercise the ACTUAL
running Postgres, Redis, and ChromaDB against whatever Phase 2 data is
currently indexed. They are the executable form of the manual verification
performed during the Phase 3 final audit (real hybrid search, real
reranking, real citation-to-chunk mapping, real organization isolation,
real Redis cache isolation).

These tests are skipped (not failed) if the required infrastructure isn't
reachable, so the suite remains runnable in environments without Docker.
They REQUIRE at least one embedded, indexed document to exist for the
retrieval-path tests; if none exists they skip with a clear message rather
than fabricating data (per the "no fake retrieval results" requirement).
"""
import sys
sys.path.insert(0, '..')

import pytest
import asyncio


def _postgres_available() -> bool:
    try:
        import psycopg2
        from utils import settings
        conn = psycopg2.connect(settings.database_url, connect_timeout=2)
        conn.close()
        return True
    except Exception:
        return False


def _redis_available() -> bool:
    try:
        import redis
        from utils import settings
        r = redis.from_url(settings.redis_url, socket_connect_timeout=2)
        r.ping()
        return True
    except Exception:
        return False


def _real_org_with_indexed_chunks():
    """Return an organization_id that has at least one embedded chunk, or
    None if no such organization exists in the current database."""
    import psycopg2
    from utils import settings

    conn = psycopg2.connect(settings.database_url, connect_timeout=2)
    cur = conn.cursor()
    cur.execute("""
        SELECT d.organization_id
        FROM ai_document_chunks c
        JOIN ai_documents d ON d.id = c.document_id
        WHERE c.embedded = true AND d.deleted_at IS NULL
        LIMIT 1;
    """)
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None


requires_postgres = pytest.mark.skipif(not _postgres_available(), reason="Postgres not reachable")
requires_redis = pytest.mark.skipif(not _redis_available(), reason="Redis not reachable")


@pytest.fixture(scope="module")
def real_org_id():
    if not _postgres_available():
        pytest.skip("Postgres not reachable")
    org_id = _real_org_with_indexed_chunks()
    if not org_id:
        pytest.skip("No organization with embedded chunks found -- seed at least one document to run real E2E tests")
    return org_id


@requires_postgres
class TestRealHybridSearch:
    """Executes the real hybrid search pipeline against actually indexed data."""

    def test_vector_search_returns_real_chunks(self, real_org_id):
        from models import get_db
        from rag.search.vector_search import vector_search

        db = next(get_db())
        results = asyncio.get_event_loop().run_until_complete(
            vector_search.search(organization_id=real_org_id, query="policy", top_k=10)
        )
        db.close()

        assert isinstance(results, list)
        assert len(results) > 0, "Expected at least one real vector search result"
        for r in results:
            assert r.chunk_id
            assert r.document_id
            assert 0.0 <= r.score <= 1.0

    def test_hybrid_search_dedupes_and_scores(self, real_org_id):
        from models import get_db
        from rag.search.hybrid_search import hybrid_search_engine
        from rag.models import SearchMode

        db = next(get_db())
        results = asyncio.get_event_loop().run_until_complete(
            hybrid_search_engine.search(
                db=db, organization_id=real_org_id, query="policy",
                mode=SearchMode.HYBRID, top_k=20, final_k=20,
            )
        )
        db.close()

        assert len(results) > 0, "Expected real hybrid search results"
        chunk_ids = [r.chunk_id for r in results]
        assert len(chunk_ids) == len(set(chunk_ids)), "Hybrid search returned duplicate chunk_ids"
        for r in results:
            assert r.final_score is not None
            assert r.hybrid_score is not None

    def test_organization_isolation_real_data(self, real_org_id):
        """A non-existent organization must never receive another org's real chunks."""
        from models import get_db
        from rag.search.hybrid_search import hybrid_search_engine
        from rag.models import SearchMode

        db = next(get_db())
        fake_org_results = asyncio.get_event_loop().run_until_complete(
            hybrid_search_engine.search(
                db=db, organization_id="00000000-0000-0000-0000-000000000000",
                query="policy", mode=SearchMode.HYBRID, top_k=20, final_k=20,
            )
        )
        db.close()

        assert fake_org_results == [], "SECURITY BUG: non-existent org received real search results"

    def test_reranker_executes_and_assigns_scores(self, real_org_id):
        from models import get_db
        from rag.search.hybrid_search import hybrid_search_engine
        from rag.reranker import reranker
        from rag.models import SearchMode

        db = next(get_db())
        results = asyncio.get_event_loop().run_until_complete(
            hybrid_search_engine.search(
                db=db, organization_id=real_org_id, query="policy",
                mode=SearchMode.HYBRID, top_k=20, final_k=20,
            )
        )
        db.close()

        if not results:
            pytest.skip("No results to rerank")

        reranked = asyncio.get_event_loop().run_until_complete(
            reranker.rerank(query="policy", results=list(results), top_k=len(results))
        )

        if reranker.enabled and reranker._load_failed is False:
            assert any(r.rerank_score is not None for r in reranked), (
                "Reranker is enabled but produced no rerank_score -- reranking was not actually executed"
            )

    def test_full_retriever_pipeline_end_to_end(self, real_org_id):
        """Query cleaning -> classification -> expansion -> hybrid -> rerank, all real."""
        from models import get_db
        from rag.retriever import retriever
        from rag.models import SearchMode

        db = next(get_db())
        result = asyncio.get_event_loop().run_until_complete(
            retriever.retrieve(
                db=db, organization_id=real_org_id, raw_query="What does the policy say?",
                mode=SearchMode.HYBRID, rerank=True, use_cache=False,
            )
        )
        db.close()

        assert result.cleaned_query
        assert result.intent is not None
        assert isinstance(result.results, list)


@requires_postgres
class TestRealCitationGrounding:
    """Proves citations are built server-side from real retrieved chunks,
    never invented, and every field traces back to an actual chunk."""

    def test_citations_map_to_real_retrieved_chunks(self, real_org_id):
        from models import get_db
        from rag.retriever import retriever
        from rag.citations import citation_engine
        from rag.models import SearchMode

        db = next(get_db())
        result = asyncio.get_event_loop().run_until_complete(
            retriever.retrieve(
                db=db, organization_id=real_org_id, raw_query="What does the policy say?",
                mode=SearchMode.HYBRID, rerank=True, use_cache=False,
            )
        )
        db.close()

        if not result.results:
            pytest.skip("No retrieval results to build citations from")

        citations = citation_engine.build_citations(result.results)
        assert len(citations) == len(result.results)

        retrieved_by_chunk_id = {r.chunk_id: r for r in result.results}
        for citation in citations:
            assert citation.chunk_id in retrieved_by_chunk_id, "Citation references a chunk that was never retrieved"
            source_chunk = retrieved_by_chunk_id[citation.chunk_id]
            assert citation.document_id == source_chunk.document_id
            assert citation.excerpt  # non-empty, derived from real chunk_text
            assert 0.0 <= citation.similarity_score <= 1.0


@requires_redis
class TestRealCacheIsolation:
    """Proves the Redis query cache cannot leak results across organizations."""

    def test_query_cache_does_not_leak_across_organizations(self):
        from rag.cache.query_cache import query_cache
        from rag.cache.redis_cache import redis_cache

        real_org = "test-cache-org-a"
        other_org = "test-cache-org-b"
        query = "isolation test query"
        payload = [{"chunk_id": "chunk-a", "document_id": "doc-a"}]

        async def _run():
            await query_cache.set(organization_id=real_org, query=query, mode="hybrid", top_k=5, value=payload)
            hit_same_org = await query_cache.get(organization_id=real_org, query=query, mode="hybrid", top_k=5)
            hit_other_org = await query_cache.get(organization_id=other_org, query=query, mode="hybrid", top_k=5)
            client = await redis_cache.get_client()
            keys = await client.keys(f"rag:query:{real_org}:*") + await client.keys(f"rag:query:{other_org}:*")
            for k in keys:
                await client.delete(k)
            return hit_same_org, hit_other_org

        hit_same_org, hit_other_org = asyncio.get_event_loop().run_until_complete(_run())

        assert hit_same_org == payload
        assert hit_other_org is None, "SECURITY BUG: Redis query cache leaked results across organizations"


@requires_postgres
class TestRealOrganizationMembershipAuthorization:
    """Regression tests for a critical authorization vulnerability found
    during the Phase 3 final audit: `require_organization` (api/dependencies.py)
    previously only checked that an `x-organization-id` header was PRESENT,
    never that the authenticated JWT's user actually belongs to that
    organization. This meant any valid user token could read ANY
    organization's documents, search results, and chat history simply by
    changing the header value. Fixed by querying `user_organizations` for
    an active membership row before authorizing the request.
    """

    @staticmethod
    def _with_real_db_override(fn):
        """Run `fn()` with any inherited `get_db` override (from other test
        modules, e.g. test_integration.py's throwaway SQLite override) removed
        for the duration of the call, then restore whatever was there before.
        These tests specifically verify behavior against the REAL Postgres
        database, so they must not silently run against a mocked SQLite DB.
        """
        from api.main import app
        from models import get_db

        previous_override = app.dependency_overrides.pop(get_db, None)
        try:
            return fn()
        finally:
            if previous_override is not None:
                app.dependency_overrides[get_db] = previous_override

    def test_membership_check_rejects_non_member(self):
        import psycopg2
        import jwt
        import time
        from fastapi.testclient import TestClient
        from utils import settings
        from api.main import app

        conn = psycopg2.connect(settings.database_url, connect_timeout=2)
        cur = conn.cursor()

        # Find a real org and a real user who is NOT a member of it.
        cur.execute("SELECT DISTINCT d.organization_id FROM ai_documents d LIMIT 1;")
        row = cur.fetchone()
        if not row:
            conn.close()
            pytest.skip("No organization with documents found")
        target_org_id = row[0]

        cur.execute("""
            SELECT u.id FROM users u
            WHERE u.id NOT IN (
                SELECT "userId" FROM user_organizations WHERE "organizationId" = %s
            )
            LIMIT 1;
        """, (target_org_id,))
        outsider_row = cur.fetchone()
        conn.close()

        if not outsider_row:
            pytest.skip("No user found who is an outsider to the target organization")

        outsider_user_id = outsider_row[0]
        token = jwt.encode(
            {"userId": outsider_user_id, "email": "outsider@test.local",
             "iat": int(time.time()), "exp": int(time.time()) + 3600},
            settings.secret_key, algorithm="HS256",
        )

        def _call():
            client = TestClient(app)
            return client.post(
                "/api/v1/search",
                json={"query": "test", "mode": "hybrid", "top_k": 5},
                headers={"Authorization": f"Bearer {token}", "x-organization-id": target_org_id},
            )

        response = self._with_real_db_override(_call)

        assert response.status_code == 403, (
            f"SECURITY REGRESSION: outsider user was able to query organization "
            f"{target_org_id} they are not a member of (status={response.status_code})"
        )

    def test_membership_check_allows_real_member(self):
        import psycopg2
        import jwt
        import time
        from fastapi.testclient import TestClient
        from utils import settings
        from api.main import app

        conn = psycopg2.connect(settings.database_url, connect_timeout=2)
        cur = conn.cursor()
        cur.execute("""
            SELECT uo."userId", uo."organizationId" FROM user_organizations uo
            JOIN ai_documents d ON d.organization_id = uo."organizationId"
            WHERE uo."isActive" = true AND uo."deletedAt" IS NULL
            LIMIT 1;
        """)
        row = cur.fetchone()
        conn.close()

        if not row:
            pytest.skip("No active member with an org that has documents found")

        member_user_id, org_id = row

        token = jwt.encode(
            {"userId": member_user_id, "email": "member@test.local",
             "iat": int(time.time()), "exp": int(time.time()) + 3600},
            settings.secret_key, algorithm="HS256",
        )

        def _call():
            client = TestClient(app)
            return client.post(
                "/api/v1/search",
                json={"query": "test", "mode": "hybrid", "top_k": 5},
                headers={"Authorization": f"Bearer {token}", "x-organization-id": org_id},
            )

        response = self._with_real_db_override(_call)

        assert response.status_code == 200, (
            f"Legitimate organization member was denied access (status={response.status_code}, body={response.text})"
        )


class TestSambaNovaConnectivity:
    """Verifies SambaNova is the configured active provider and reports
    connectivity status honestly -- never claims success without a real key."""

    def test_sambanova_is_active_provider(self):
        from utils import settings
        assert settings.llm_provider == "sambanova"

    def test_sambanova_provider_buildable_from_factory(self):
        from rag.llm import get_llm_provider
        provider = get_llm_provider(name="sambanova")
        assert provider.provider_name == "sambanova"
        assert provider.model  # configured model name is present

    def test_sambanova_key_presence_reported_honestly(self):
        """Does not fabricate a successful connection when no key is configured.
        This test documents the actual blocker state rather than skipping silently."""
        from utils import settings

        if not settings.sambanova_api_key:
            pytest.skip("BLOCKER: SAMBANOVA_API_KEY not configured -- live connectivity cannot be verified")
        else:
            from rag.llm import get_llm_provider

            provider = get_llm_provider(name="sambanova")
            healthy = asyncio.get_event_loop().run_until_complete(provider.health_check())
            assert healthy is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
