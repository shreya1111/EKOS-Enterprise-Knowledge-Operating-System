"""Knowledge Agent: reasons over the knowledge graph specifically (org
structure, ownership, dependencies) rather than document text."""
from agents.state import AgentState
from agents.nodes.common import call_tool, trace_event, timed_node


async def knowledge_agent_node(state: AgentState, config) -> dict:
    """Searches the graph for entities relevant to the task, then expands
    the top match's neighborhood so the reviewer/summarizer has relationship
    context (managers, dependencies, department membership, etc.)."""
    org_id = state["organization_id"]

    my_tasks = [t for t in state["tasks"] if t["agent"] == "knowledge"]
    query_text = my_tasks[0]["description"] if my_tasks else state["query"]

    with timed_node() as timer:
        search_data, search_record = await call_tool(
            state, "knowledge", "graph_search", organization_id=org_id, query=query_text, limit=5
        )

        tool_calls = [search_record]
        neighborhood_context = []

        if search_data:
            top_node_id = search_data[0]["id"]
            neighborhood_data, neighborhood_record = await call_tool(
                state, "knowledge", "graph_neighborhood", organization_id=org_id, node_id=top_node_id, hops=1
            )
            tool_calls.append(neighborhood_record)
            if neighborhood_data:
                neighborhood_context = [
                    {"type": "relationship", **rel} for rel in neighborhood_data.get("relationships", [])
                ]

    combined_context = (search_data or []) + neighborhood_context

    return {
        "graph_context": combined_context,
        "tool_calls": tool_calls,
        "agent_outputs": {
            "knowledge": f"Analyzed knowledge graph: {len(search_data or [])} entities, "
                          f"{len(neighborhood_context)} related relationship(s)"
        },
        "execution_trace": [
            trace_event(
                "knowledge_agent", "completed", input_summary=query_text,
                output_summary=f"{len(combined_context)} graph context item(s)", duration_ms=timer.duration_ms,
            )
        ],
    }
