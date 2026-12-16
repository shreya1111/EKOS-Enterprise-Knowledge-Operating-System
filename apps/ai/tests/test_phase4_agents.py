"""Unit tests for the Phase 4 multi-agent system: Planner Agent, tool
registry/tool calling, and the full LangGraph orchestration flow.

Follows the conventions of `tests/test_rag_pipeline.py`: plain pytest classes,
LLM provider calls mocked via `unittest.mock.patch` at the
`OpenAICompatibleProvider.generate` boundary (never hitting a real, rate-
limited external API in the test suite), `pytest.mark.asyncio` for async
test functions (`asyncio: mode=Mode.STRICT` per pytest.ini requires this
explicit marker).
"""
import sys
sys.path.insert(0, '..')

import uuid
import pytest
import pytest_asyncio
from unittest.mock import patch, AsyncMock, MagicMock

from graph.connection import init_graph_db, close_graph_db, neo4j_connection
from rag.llm.base_provider import LLMResponse
from agents.planner import planner_agent
from agents.state import new_initial_state
from agents.orchestrator import get_compiled_graph
from agents.tools import tool_registry

TEST_ORG_ID = "test-org-phase4-agents"


@pytest_asyncio.fixture(autouse=True)
async def graph_db():
    """
    Connect to Neo4j fresh for EACH test function and close afterward.

    Must be function-scoped (not module-scoped with a manually-managed
    event loop): pytest-asyncio's strict mode gives every `async def` test
    its own event loop by default, and the Neo4j async driver's connections
    are bound to whichever event loop was active when `connect()` ran. A
    module-scoped fixture that connects once via a separate manually-driven
    loop produces "AttributeError: 'NoneType' object has no attribute
    'send'" / "Future attached to a different loop" errors on every
    subsequent query from a different test's loop (this exact class of bug
    was diagnosed for the Phase 4 graph API test file, and reproduced again
    here before this fix).
    """
    await init_graph_db()
    yield
    await neo4j_connection.run_query(
        "MATCH (n) WHERE n.organization_id = $org DETACH DELETE n", {"org": TEST_ORG_ID}
    )
    await close_graph_db()


def _fake_provider_generate(system_marker_to_response: dict, default_response: str = "Default response."):
    """Build a fake `generate()` that dispatches based on a marker string
    found in the system prompt, so different agent LLM calls in the same
    graph run can be controlled independently within one test."""

    async def _fake_generate(self, messages):
        system_content = messages[0].content if messages else ""
        for marker, response_content in system_marker_to_response.items():
            if marker in system_content:
                return LLMResponse(content=response_content, model="fake", provider="fake")
        return LLMResponse(content=default_response, model="fake", provider="fake")

    return _fake_generate


class TestPlannerAgent:
    """Tests for agents.planner.planner_agent.PlannerAgent."""

    @pytest.mark.asyncio
    async def test_plan_parses_valid_llm_response(self):
        fake_response = LLMResponse(
            content='{"tasks": [{"agent": "search", "description": "find X"}, {"agent": "knowledge", "description": "trace Y"}]}',
            model="fake", provider="fake",
        )
        with patch(
            "rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate",
            new=AsyncMock(return_value=fake_response),
        ):
            tasks = await planner_agent.plan(query="test query", conversation_history=[])

        assert len(tasks) == 2
        assert tasks[0]["agent"] == "search"
        assert tasks[1]["agent"] == "knowledge"
        assert all(t["status"] == "pending" for t in tasks)
        assert all("id" in t for t in tasks)

    @pytest.mark.asyncio
    async def test_plan_falls_back_on_invalid_json(self):
        fake_response = LLMResponse(content="not valid json at all", model="fake", provider="fake")
        with patch(
            "rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate",
            new=AsyncMock(return_value=fake_response),
        ):
            tasks = await planner_agent.plan(query="fallback test", conversation_history=[])

        assert len(tasks) == 1
        assert tasks[0]["agent"] == "search"
        assert tasks[0]["description"] == "fallback test"

    @pytest.mark.asyncio
    async def test_plan_falls_back_on_llm_provider_error(self):
        from rag.llm.base_provider import LLMProviderError

        with patch(
            "rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate",
            new=AsyncMock(side_effect=LLMProviderError("sambanova", "boom")),
        ):
            tasks = await planner_agent.plan(query="error test", conversation_history=[])

        assert len(tasks) == 1
        assert tasks[0]["agent"] == "search"

    @pytest.mark.asyncio
    async def test_plan_skips_tasks_with_invalid_agent_name(self):
        fake_response = LLMResponse(
            content='{"tasks": [{"agent": "not_a_real_agent", "description": "bad"}, {"agent": "research", "description": "good"}]}',
            model="fake", provider="fake",
        )
        with patch(
            "rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate",
            new=AsyncMock(return_value=fake_response),
        ):
            tasks = await planner_agent.plan(query="test", conversation_history=[])

        assert len(tasks) == 1
        assert tasks[0]["agent"] == "research"

    @pytest.mark.asyncio
    async def test_plan_respects_max_tasks_limit(self):
        from utils import settings

        many_tasks = ", ".join(
            f'{{"agent": "search", "description": "task {i}"}}' for i in range(settings.agent_planner_max_tasks + 5)
        )
        fake_response = LLMResponse(content=f'{{"tasks": [{many_tasks}]}}', model="fake", provider="fake")
        with patch(
            "rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate",
            new=AsyncMock(return_value=fake_response),
        ):
            tasks = await planner_agent.plan(query="test", conversation_history=[])

        assert len(tasks) <= settings.agent_planner_max_tasks


class TestToolRegistry:
    """Tests for agents.tools.tool_registry and individual tool execution."""

    def test_all_expected_tools_registered(self):
        tool_names = {t["name"] for t in tool_registry.list_tools()}
        expected = {
            "graph_search", "entity_lookup", "relationship_lookup", "dependency_traversal",
            "graph_neighborhood", "semantic_search", "metadata_search", "citation_retrieval",
            "document_lookup", "document_preview",
        }
        assert expected.issubset(tool_names)

    def test_get_unknown_tool_raises_keyerror(self):
        with pytest.raises(KeyError):
            tool_registry.get("not_a_real_tool")

    @pytest.mark.asyncio
    async def test_graph_search_tool_executes_against_real_neo4j(self):
        # Seed one node directly so the tool has something deterministic to find.
        await neo4j_connection.run_query(
            "CREATE (n:Employee {id: $id, organization_id: $org, name: $name, normalized_name: $norm, "
            "mention_count: 1, created_at: datetime(), updated_at: datetime()})",
            {"id": str(uuid.uuid4()), "org": TEST_ORG_ID, "name": "Tool Test Person", "norm": "tool test person"},
        )

        tool = tool_registry.get("graph_search")
        result = await tool.run(organization_id=TEST_ORG_ID, query="Tool Test Person")

        assert result.success is True
        assert len(result.data) >= 1
        assert result.data[0]["name"] == "Tool Test Person"

    @pytest.mark.asyncio
    async def test_tool_run_wraps_exceptions_into_failed_result(self):
        tool = tool_registry.get("entity_lookup")
        # Missing required 'node_id' kwarg should be caught by ToolResult, not raise.
        result = await tool.run(organization_id=TEST_ORG_ID)

        assert result.success is False
        assert result.error is not None


class TestAgentOrchestration:
    """End-to-end LangGraph workflow tests: Coordinator -> Planner -> parallel
    agents -> Summarization -> Reviewer -> END, with the LLM boundary mocked."""

    @pytest.mark.asyncio
    async def test_full_workflow_reaches_end_with_single_task_plan(self):
        from models.database import SessionLocal

        db = SessionLocal()
        try:
            fake_generate = _fake_provider_generate(
                {
                    "Planner Agent": '{"tasks": [{"agent": "search", "description": "find test entity"}]}',
                    "Reviewer Agent": '{"approved": true, "notes": ""}',
                },
                default_response="The answer is 42.",
            )

            with patch("rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate", new=fake_generate):
                app = get_compiled_graph()
                state = new_initial_state(
                    organization_id=TEST_ORG_ID, user_id="user-1", session_id=str(uuid.uuid4()),
                    query="test query",
                )
                config = {"configurable": {"thread_id": str(uuid.uuid4()), "db": db}, "recursion_limit": 30}

                result = await app.ainvoke(state, config=config)

            assert result["final_answer"] == "The answer is 42."
            assert len(result["tasks"]) == 1
            assert result["tasks"][0]["agent"] == "search"
            assert "search" in result["agent_outputs"]
            assert "summarization" in result["agent_outputs"]
            assert "reviewer" in result["agent_outputs"]
            assert result["errors"] == []
        finally:
            db.close()

    @pytest.mark.asyncio
    async def test_full_workflow_with_max_fanout_and_bounded_revision_loop(self):
        """Stress test: all 4 parallel agents + reviewer ALWAYS rejects.
        Must still terminate (bounded by AGENT_REVIEWER_MAX_RETRIES) and
        reach a final_answer, proving the summarization<->reviewer cycle
        cannot loop indefinitely."""
        from models.database import SessionLocal
        from utils import settings

        db = SessionLocal()
        try:
            all_agents_plan = (
                '{"tasks": ['
                '{"agent": "research", "description": "t1"},'
                '{"agent": "search", "description": "t2"},'
                '{"agent": "knowledge", "description": "t3"},'
                '{"agent": "compliance", "description": "t4"}'
                ']}'
            )
            fake_generate = _fake_provider_generate(
                {
                    "Planner Agent": all_agents_plan,
                    "Reviewer Agent": '{"approved": false, "notes": "always reject"}',
                    "Compliance Agent": '{"flags": []}',
                },
                default_response="Draft answer.",
            )

            with patch("rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate", new=fake_generate):
                app = get_compiled_graph()
                state = new_initial_state(
                    organization_id=TEST_ORG_ID, user_id="user-1", session_id=str(uuid.uuid4()),
                    query="stress test query",
                )
                config = {"configurable": {"thread_id": str(uuid.uuid4()), "db": db}, "recursion_limit": 40}

                result = await app.ainvoke(state, config=config)

            # Must terminate with a final answer despite the reviewer never approving.
            assert result["final_answer"] != ""
            assert result["revision_count"] >= settings.agent_reviewer_max_retries
            assert len(result["tasks"]) == 4
        finally:
            db.close()

    @pytest.mark.asyncio
    async def test_workflow_records_execution_trace_for_every_node(self):
        from models.database import SessionLocal

        db = SessionLocal()
        try:
            fake_generate = _fake_provider_generate(
                {
                    "Planner Agent": '{"tasks": [{"agent": "knowledge", "description": "trace test"}]}',
                    "Reviewer Agent": '{"approved": true, "notes": ""}',
                },
                default_response="Traced answer.",
            )

            with patch("rag.llm.openai_compatible_provider.OpenAICompatibleProvider.generate", new=fake_generate):
                app = get_compiled_graph()
                state = new_initial_state(
                    organization_id=TEST_ORG_ID, user_id="user-1", session_id=str(uuid.uuid4()),
                    query="trace test",
                )
                config = {"configurable": {"thread_id": str(uuid.uuid4()), "db": db}, "recursion_limit": 30}

                result = await app.ainvoke(state, config=config)

            traced_nodes = {e["node_name"] for e in result["execution_trace"]}
            assert "coordinator" in traced_nodes
            assert "planner" in traced_nodes
            assert "knowledge_agent" in traced_nodes
            assert "summarization_agent" in traced_nodes
            assert "reviewer_agent" in traced_nodes
        finally:
            db.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
