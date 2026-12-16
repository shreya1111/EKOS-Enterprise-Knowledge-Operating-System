"""Search Agent: combines knowledge graph search + RAG search for targeted lookups."""
import asyncio

from agents.state import AgentState
from agents.nodes.common import call_tool, trace_event, timed_node
from utils import settings


async def search_agent_node(state: AgentState, config) -> dict:
    """Runs graph search AND semantic search in parallel for the assigned
    task, merging both into graph_context/search_context. This is what the
    task spec means by 'Search: Use graph + RAG'."""
    db = config["configurable"]["db"]
    org_id = state["organization_id"]

    my_tasks = [t for t in state["tasks"] if t["agent"] == "search"]
    query_text = my_tasks[0]["description"] if my_tasks else state["query"]

    with timed_node() as timer:
        graph_call, search_call = await asyncio.gather(
            call_tool(state, "search", "graph_search", organization_id=org_id, query=query_text, limit=10),
            call_tool(
                state, "search", "semantic_search", organization_id=org_id, db=db, query=query_text,
                top_k=settings.agent_max_search_context_items,
            ),
        )

    graph_data, graph_record = graph_call
    search_data, search_record = search_call

    return {
        "graph_context": graph_data or [],
        "search_context": search_data or [],
        "tool_calls": [graph_record, search_record],
        "agent_outputs": {
            "search": f"Graph: {graph_record['result_summary']}. Documents: {search_record['result_summary']}."
        },
        "execution_trace": [
            trace_event(
                "search_agent", "completed", input_summary=query_text,
                output_summary=f"{len(graph_data or [])} graph entities, {len(search_data or [])} document chunks",
                duration_ms=timer.duration_ms,
            )
        ],
    }
