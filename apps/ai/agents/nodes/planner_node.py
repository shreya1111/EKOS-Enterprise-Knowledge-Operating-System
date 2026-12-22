"""Planner node: wraps `agents.planner.planner_agent` for use inside the LangGraph graph."""
from langgraph.types import Send

from agents.state import AgentState
from agents.planner import planner_agent
from agents.nodes.common import trace_event, timed_node

_AGENT_NODE_NAMES = {"research": "research_agent", "search": "search_agent", "knowledge": "knowledge_agent", "compliance": "compliance_agent"}


async def planner_node(state: AgentState, config) -> dict:
    """Produce the task plan and store it in state. Routing to parallel
    agent nodes happens in `route_to_agents` (a separate conditional-edges
    function), since LangGraph node functions return state updates, not
    routing decisions."""
    with timed_node() as timer:
        tasks = await planner_agent.plan(
            query=state["query"],
            conversation_history=state["conversation_history"],
            provider_name=state.get("provider_name"),
        )

    return {
        "tasks": tasks,
        "execution_trace": [
            trace_event(
                "planner", "completed", input_summary=state["query"],
                output_summary=f"{len(tasks)} task(s): " + ", ".join(t["agent"] for t in tasks),
                duration_ms=timer.duration_ms,
            )
        ],
    }


def route_to_agents(state: AgentState) -> list:
    """Conditional-edges routing function: fan out to one parallel branch
    per distinct agent type present in the plan, using LangGraph's `Send`
    primitive. Each branch receives the FULL current state (not a
    stripped-down copy) so every agent node has access to organization_id,
    query, conversation_history, etc."""
    distinct_agents = {t["agent"] for t in state["tasks"]}
    node_names = [_AGENT_NODE_NAMES[a] for a in distinct_agents if a in _AGENT_NODE_NAMES]

    if not node_names:
        # Should never happen given the planner's fallback plan, but guard
        # against an empty fan-out (LangGraph requires at least one Send).
        node_names = ["search_agent"]

    return [Send(name, state) for name in node_names]
