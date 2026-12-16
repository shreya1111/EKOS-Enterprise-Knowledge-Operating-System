"""Reviewer Agent: validates the draft answer and can request revision (bounded retries)."""
import json
import re

from rag.llm import get_llm_provider
from rag.llm.base_provider import LLMMessage, LLMProviderError
from agents.state import AgentState
from agents.nodes.common import trace_event, timed_node
from agents.nodes.reviewer_prompts import REVIEWER_SYSTEM_PROMPT
from utils import logger, settings

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_review(raw_content: str) -> dict:
    content = raw_content.strip()
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        match = _JSON_BLOCK_RE.search(content)
        if not match:
            return {"approved": True, "notes": ""}
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {"approved": True, "notes": ""}

    return {
        "approved": bool(payload.get("approved", True)),
        "notes": str(payload.get("notes", "")).strip(),
    }


async def reviewer_agent_node(state: AgentState, config) -> dict:
    """Reviews the draft answer. Never raises -- LLM failures fail open
    (approve the draft) so a reviewer outage never blocks a response from
    reaching the user."""
    provider = get_llm_provider(name=state.get("provider_name") or settings.agent_llm_provider)

    messages = [
        LLMMessage(role="system", content=REVIEWER_SYSTEM_PROMPT),
        LLMMessage(
            role="user",
            content=f"User query: {state['query']}\n\nDraft answer:\n{state['draft_answer']}",
        ),
    ]

    with timed_node() as timer:
        try:
            response = await provider.generate(messages)
            review = _parse_review(response.content)
        except LLMProviderError as e:
            logger.error("Reviewer agent LLM call failed, approving draft by default", error=str(e))
            review = {"approved": True, "notes": ""}

    approved = review["approved"] or state["revision_count"] >= settings.agent_reviewer_max_retries

    result = {
        "reviewer_notes": review["notes"],
        "revision_count": state["revision_count"] + (0 if approved else 1),
        "agent_outputs": {"reviewer": "Approved" if approved else f"Revision requested: {review['notes']}"},
        "execution_trace": [
            trace_event(
                "reviewer_agent", "completed",
                input_summary=state["draft_answer"][:200],
                output_summary=f"approved={approved}",
                duration_ms=timer.duration_ms,
            )
        ],
    }

    if approved:
        result["final_answer"] = state["draft_answer"]

    return result


def reviewer_route(state: AgentState) -> str:
    """Conditional edge: loop back to summarization for revision, or finish.
    Bounded by `agent_reviewer_max_retries` to prevent infinite loops."""
    if state.get("final_answer"):
        return "done"

    revision_count = state.get("revision_count", 0)
    max_retries = getattr(settings, "agent_reviewer_max_retries", 0)
    if revision_count >= max_retries:
        return "done"

    return "revise"
