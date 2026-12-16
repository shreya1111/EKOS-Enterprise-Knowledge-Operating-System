"""Compliance Agent: checks the query and gathered context for policy violations."""
import json
import re

from rag.llm import get_llm_provider
from rag.llm.base_provider import LLMMessage, LLMProviderError
from agents.state import AgentState
from agents.nodes.common import trace_event, timed_node
from agents.nodes.compliance_prompts import COMPLIANCE_SYSTEM_PROMPT
from utils import logger, settings

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_flags(raw_content: str) -> list:
    content = raw_content.strip()
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        match = _JSON_BLOCK_RE.search(content)
        if not match:
            return []
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return []

    flags = payload.get("flags", [])
    if not isinstance(flags, list):
        return []
    return [str(f) for f in flags if str(f).strip()]


async def compliance_agent_node(state: AgentState, config) -> dict:
    """Checks gathered search/graph context against policy considerations.
    Never raises -- a failed compliance check degrades to 'no flags' rather
    than blocking the whole pipeline, since compliance is advisory here, not
    a hard access-control gate (access control is already enforced by
    `require_organization` before any agent code runs)."""
    my_tasks = [t for t in state["tasks"] if t["agent"] == "compliance"]
    query_text = my_tasks[0]["description"] if my_tasks else state["query"]

    context_preview = "\n".join(
        c.get("chunk_text", "") or c.get("name", "") for c in (state.get("search_context") or [])[:5]
    )[:2000]

    provider = get_llm_provider(name=state.get("provider_name") or settings.agent_llm_provider)
    messages = [
        LLMMessage(role="system", content=COMPLIANCE_SYSTEM_PROMPT),
        LLMMessage(role="user", content=f"Query: {query_text}\n\nRetrieved context:\n{context_preview}"),
    ]

    flags = []
    with timed_node() as timer:
        try:
            response = await provider.generate(messages)
            flags = _parse_flags(response.content)
        except LLMProviderError as e:
            logger.error("Compliance agent LLM call failed", error=str(e))

    return {
        "compliance_flags": flags,
        "agent_outputs": {"compliance": f"{len(flags)} compliance flag(s) raised" if flags else "No compliance concerns found"},
        "execution_trace": [
            trace_event(
                "compliance_agent", "completed", input_summary=query_text,
                output_summary=f"{len(flags)} flag(s)", duration_ms=timer.duration_ms,
            )
        ],
    }
