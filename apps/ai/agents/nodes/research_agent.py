"""Research Agent: collects general enterprise information via semantic + metadata search."""
from agents.state import AgentState
from agents.nodes.common import call_tool, trace_event, timed_node
from utils import settings


async def research_agent_node(state: AgentState, config) -> dict:
    """Runs semantic search (and metadata search as a light complement) over
    enterprise documents for the current query/task, populating
    `search_context`."""
    db = config["configurable"]["db"]
    org_id = state["organization_id"]

    # Find the task(s) assigned to this agent (may be more than one if the
    # planner produced multiple "research" tasks).
    my_tasks = [t for t in state["tasks"] if t["agent"] == "research"]
    query_text = my_tasks[0]["description"] if my_tasks else state["query"]

    with timed_node() as timer:
        data, record = await call_tool(
            state, "research", "semantic_search",
            organization_id=org_id, db=db, query=query_text,
            top_k=settings.agent_max_search_context_items,
        )

    context_items = data or []

    return {
        "search_context": context_items,
        "tool_calls": [record],
        "agent_outputs": {"research": f"Retrieved {len(context_items)} relevant document chunk(s) for: {query_text}"},
        "execution_trace": [
            trace_event(
                "research_agent", "completed", input_summary=query_text,
                output_summary=record["result_summary"], duration_ms=timer.duration_ms,
            )
        ],
    }
