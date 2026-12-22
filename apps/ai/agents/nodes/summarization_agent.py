"""Summarization Agent: synthesizes all gathered agent context into a draft answer."""
from rag.llm import get_llm_provider
from rag.llm.base_provider import LLMMessage, LLMProviderError
from rag.citations import citation_engine
from rag.models import SearchResultItem
from agents.state import AgentState
from agents.nodes.common import trace_event, timed_node
from agents.nodes.summarization_prompts import SUMMARIZATION_SYSTEM_PROMPT
from utils import logger, settings


def _format_document_context(search_context: list) -> tuple:
    """Render document search_context items as a numbered block and build
    matching Citation objects, mirroring `rag.prompt.prompt_builder`'s
    citation numbering convention."""
    valid_items = [c for c in search_context if isinstance(c, dict) and c.get("chunk_text")]

    lines = []
    for idx, item in enumerate(valid_items, start=1):
        title = item.get("document_title") or item.get("document_filename") or item.get("document_id", "unknown")
        lines.append(f"[{idx}] Source: {title}\n{item['chunk_text'][:600]}")

    citations = []
    if valid_items:
        try:
            result_items = [SearchResultItem(**item) for item in valid_items]
            citations = citation_engine.build_citations(result_items)
        except Exception as e:
            logger.warning("Failed to build citations from agent search_context", error=str(e))

    return "\n\n".join(lines), citations


def _format_graph_context(graph_context: list) -> str:
    """Render graph_context items (entities and/or relationships) as plain-language lines."""
    lines = []
    for item in graph_context[: settings.agent_max_graph_context_items]:
        if item.get("type") == "relationship" or "source_id" in item:
            lines.append(f"- {item.get('type', 'related to')}: {item.get('source_id', '?')} -> {item.get('target_id', '?')}")
        elif "label" in item and "name" in item:
            lines.append(f"- Entity: {item['name']} ({item['label']})")
    return "\n".join(lines)


async def summarization_agent_node(state: AgentState, config) -> dict:
    """Compose the draft answer from all agent_outputs + graph_context +
    search_context + compliance_flags gathered so far."""
    provider = get_llm_provider(name=state.get("provider_name") or settings.agent_llm_provider, model=state.get("model"))

    doc_context_block, citations = _format_document_context(state.get("search_context") or [])
    graph_context_block = _format_graph_context(state.get("graph_context") or [])

    compliance_block = ""
    if state.get("compliance_flags"):
        compliance_block = "Compliance flags:\n" + "\n".join(f"- {f}" for f in state["compliance_flags"]) + "\n\n"

    revision_note = ""
    if state.get("reviewer_notes"):
        revision_note = f"\n\nThe previous draft was reviewed and needs revision. Reviewer feedback: {state['reviewer_notes']}"

    user_content = (
        f"User query: {state['query']}\n\n"
        f"Document context:\n{doc_context_block or '(none)'}\n\n"
        f"Knowledge graph context:\n{graph_context_block or '(none)'}\n\n"
        f"{compliance_block}"
        f"Compose the answer now.{revision_note}"
    )

    messages = [
        LLMMessage(role="system", content=SUMMARIZATION_SYSTEM_PROMPT),
        LLMMessage(role="user", content=user_content),
    ]

    with timed_node() as timer:
        try:
            response = await provider.generate(messages)
            draft = (response.content or "").strip() or "The model returned an empty response. Please try again."
        except LLMProviderError as e:
            logger.error("Summarization agent LLM call failed", error=str(e))
            draft = (
                "I'm sorry, I couldn't generate a response right now due to a temporary issue "
                "with the language model provider. Please try again in a moment."
            )

    used_citations = citation_engine.filter_used_citations(draft, citations) if citations else []

    return {
        "draft_answer": draft,
        "citations": [c.dict() for c in used_citations],
        "agent_outputs": {"summarization": "Draft answer composed"},
        "execution_trace": [
            trace_event(
                "summarization_agent", "completed", input_summary=state["query"],
                output_summary=draft[:200], duration_ms=timer.duration_ms,
            )
        ],
    }
