"""LangGraph StateGraph assembly for the multi-agent system.

Workflow:
    Coordinator -> Planner -> [Research | Search | Knowledge | Compliance] (parallel, fan-out)
                -> Summarization -> Reviewer -> (loop back to Summarization on rejection,
                   bounded by AGENT_REVIEWER_MAX_RETRIES) -> END

"Coordinator" here is the entry node that initializes/validates state before
planning runs (per the task's "Coordinator manages agent execution"
responsibility) -- the heavier orchestration responsibilities (parallel
execution, retries, failure recovery) are implemented via LangGraph's native
primitives (`Send`, `retry_policy`, `timeout`, conditional edges) rather than
hand-rolled in the coordinator, since that's what those primitives exist for.

Failure recovery: each parallel agent node has a `retry_policy` (bounded
retries with backoff) and a `timeout`. If an agent node still raises after
retries, LangGraph's `error_handler` on that node returns a partial-state
update recording the failure in `errors` and `agent_outputs` rather than
letting the whole graph invocation fail -- so one broken agent (e.g. a
transient Neo4j hiccup) cannot take down responses for other agents' work.
"""
from datetime import timedelta

from langgraph.graph import StateGraph, END, START
from langgraph.types import RetryPolicy
from langgraph.checkpoint.memory import InMemorySaver

from agents.state import AgentState
from agents.nodes.planner_node import planner_node, route_to_agents
from agents.nodes.research_agent import research_agent_node
from agents.nodes.search_agent import search_agent_node
from agents.nodes.knowledge_agent import knowledge_agent_node
from agents.nodes.compliance_agent import compliance_agent_node
from agents.nodes.summarization_agent import summarization_agent_node
from agents.nodes.reviewer_agent import reviewer_agent_node, reviewer_route
from agents.nodes.common import trace_event
from utils import logger, settings

_AGENT_NODE_NAMES = ["research_agent", "search_agent", "knowledge_agent", "compliance_agent"]


async def coordinator_node(state: AgentState, config) -> dict:
    """Entry node: records the start of orchestration in the execution
    trace. Kept intentionally simple -- actual execution management (retries,
    parallelism, timeouts) is delegated to LangGraph's node-level primitives
    configured in `build_agent_graph`, not reimplemented here."""
    return {
        "execution_trace": [
            trace_event("coordinator", "started", input_summary=state["query"], output_summary="Orchestration started")
        ],
    }


def _make_agent_error_handler(node_name: str):
    """Build an `error_handler` for a parallel agent node: swallow the
    exception into `errors`/`agent_outputs` instead of failing the whole
    graph run, so other parallel branches' work is preserved."""

    def _handler(state: AgentState, error: Exception) -> dict:
        logger.error("Agent node failed after retries", node=node_name, error=str(error))
        return {
            "errors": [f"{node_name} failed: {error}"],
            "agent_outputs": {node_name.replace("_agent", ""): f"Failed: {error}"},
            "execution_trace": [
                trace_event(node_name, "failed", error_message=str(error))
            ],
        }

    return _handler


def build_agent_graph() -> StateGraph:
    """Construct (but do not compile) the multi-agent StateGraph."""
    graph = StateGraph(AgentState)

    retry_policy = RetryPolicy(max_attempts=settings.agent_node_max_retries + 1, initial_interval=0.5, backoff_factor=2.0)
    node_timeout = settings.agent_execution_timeout_seconds

    graph.add_node("coordinator", coordinator_node)
    graph.add_node("planner", planner_node, retry_policy=retry_policy, timeout=node_timeout)

    graph.add_node(
        "research_agent", research_agent_node, retry_policy=retry_policy, timeout=node_timeout,
        error_handler=_make_agent_error_handler("research_agent"),
    )
    graph.add_node(
        "search_agent", search_agent_node, retry_policy=retry_policy, timeout=node_timeout,
        error_handler=_make_agent_error_handler("search_agent"),
    )
    graph.add_node(
        "knowledge_agent", knowledge_agent_node, retry_policy=retry_policy, timeout=node_timeout,
        error_handler=_make_agent_error_handler("knowledge_agent"),
    )
    graph.add_node(
        "compliance_agent", compliance_agent_node, retry_policy=retry_policy, timeout=node_timeout,
        error_handler=_make_agent_error_handler("compliance_agent"),
    )

    graph.add_node("summarization_agent", summarization_agent_node, retry_policy=retry_policy, timeout=node_timeout)
    graph.add_node("reviewer_agent", reviewer_agent_node, retry_policy=retry_policy, timeout=node_timeout)

    graph.add_edge(START, "coordinator")
    graph.add_edge("coordinator", "planner")

    # Fan-out: planner routes to a variable subset of parallel agent nodes
    # depending on which agent types appear in the generated task plan.
    graph.add_conditional_edges("planner", route_to_agents, _AGENT_NODE_NAMES)

    # Join: every parallel agent branch feeds into summarization once its
    # branch completes (LangGraph waits for all Send-dispatched branches
    # before running a node all of them point to).
    for agent_node in _AGENT_NODE_NAMES:
        graph.add_edge(agent_node, "summarization_agent")

    graph.add_edge("summarization_agent", "reviewer_agent")

    # Reviewer loop: bounded by revision_count vs AGENT_REVIEWER_MAX_RETRIES
    # (enforced inside reviewer_agent_node itself, which force-approves once
    # the limit is reached -- this prevents infinite loop risk at the graph
    # level too, since "revise" always terminates eventually).
    graph.add_conditional_edges(
        "reviewer_agent", reviewer_route, {"revise": "summarization_agent", "done": END}
    )

    return graph


_compiled_graph = None


def get_compiled_graph():
    """Return a process-wide compiled graph with an in-memory checkpointer.

    Uses `InMemorySaver` (LangGraph's built-in checkpointer) rather than a
    custom Postgres-backed one: conversation-level persistence (the actual
    durable record of what was asked/answered) is handled separately by
    `models.AgentSession`/`AgentMessage` in Postgres (see
    `agents.memory.agent_session_manager`), matching how Phase 3 chat
    persists conversation history in Postgres while still being stateless
    per-request. The checkpointer here only needs to survive a single
    in-flight run (for LangGraph's internal retry/resume mechanics), not
    survive a process restart.
    """
    global _compiled_graph
    if _compiled_graph is None:
        graph = build_agent_graph()
        _compiled_graph = graph.compile(checkpointer=InMemorySaver())
    return _compiled_graph
