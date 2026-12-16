"""Constructs LLM prompts from user question + retrieved context + instructions.

Produces a list of `LLMMessage` (system/user/assistant) ready to hand to any
`BaseLLMProvider`, keeping prompt construction fully provider-agnostic.
"""
from typing import List, Optional

from rag.models import SearchResultItem, ChatMessageResponse
from rag.llm.base_provider import LLMMessage
from rag.prompt.context_compressor import context_compressor
from ingestion.chunking.token_counter import token_counter
from utils import logger, settings

SYSTEM_PROMPT_TEMPLATE = """You are the EKOS Enterprise Assistant, an AI that answers employee questions strictly using the organization's internal knowledge base.

Instructions:
- Answer ONLY using the provided context. If the context does not contain the answer, say you don't have enough information in the knowledge base to answer.
- Every factual claim must be traceable to a numbered source in the context, e.g. [1], [2].
- Be concise, professional, and directly answer the question first before elaborating.
- Never fabricate document names, page numbers, or citations.
- If the user asks something unrelated to the organization's documents, politely redirect them to ask a knowledge-base related question.
"""


class PromptBuilder:
    """Builds provider-agnostic chat prompts from retrieved context and history."""

    def build_context_block(self, results: List[SearchResultItem]) -> str:
        """Render retrieved chunks as a numbered context block for citation."""
        lines = []

        for idx, result in enumerate(results, start=1):
            location_bits = []
            if result.document_title:
                location_bits.append(result.document_title)
            if result.page_number:
                location_bits.append(f"page {result.page_number}")
            if result.section:
                location_bits.append(result.section)

            location = " | ".join(location_bits) if location_bits else result.document_id

            lines.append(f"[{idx}] Source: {location}\n{result.chunk_text.strip()}")

        return "\n\n".join(lines)

    def build_messages(
        self,
        question: str,
        context_results: List[SearchResultItem],
        conversation_history: Optional[List[ChatMessageResponse]] = None,
        max_context_tokens: Optional[int] = None,
        max_prompt_tokens: Optional[int] = None,
    ) -> List[LLMMessage]:
        """
        Build the full message list for an LLM call.

        Args:
            question: the current user question
            context_results: ranked/reranked retrieved chunks
            conversation_history: prior turns in the session (already trimmed
                by the memory/session manager to `chat_history_max_turns`)
            max_context_tokens: token budget for the retrieved context block
            max_prompt_tokens: overall token budget guard for the full prompt

        Returns:
            List of LLMMessage (system, [history...], user)
        """
        max_context_tokens = max_context_tokens or settings.max_context_tokens
        max_prompt_tokens = max_prompt_tokens or settings.max_prompt_tokens

        compressed_results, context_tokens = context_compressor.compress(
            context_results, max_tokens=max_context_tokens
        )

        context_block = self.build_context_block(compressed_results)

        messages: List[LLMMessage] = [LLMMessage(role="system", content=SYSTEM_PROMPT_TEMPLATE)]

        if conversation_history:
            for turn in conversation_history:
                role = "assistant" if turn.role.value == "assistant" else "user"
                messages.append(LLMMessage(role=role, content=turn.content))

        user_content = (
            f"Context from the knowledge base:\n\n{context_block}\n\n"
            f"---\n\nQuestion: {question}\n\n"
            f"Answer the question using only the context above, citing sources like [1], [2] where relevant."
        )

        messages.append(LLMMessage(role="user", content=user_content))

        # Guard against runaway prompt size (defensive; context_compressor already bounds context).
        total_tokens = sum(token_counter.count_tokens(m.content) for m in messages)
        if total_tokens > max_prompt_tokens:
            logger.warning(
                "Prompt exceeds token budget after compression; truncating oldest history",
                total_tokens=total_tokens,
                budget=max_prompt_tokens,
            )
            while len(messages) > 2 and total_tokens > max_prompt_tokens:
                # Drop oldest history message (index 1, right after system prompt)
                removed = messages.pop(1)
                total_tokens -= token_counter.count_tokens(removed.content)

        return messages

    def build_suggested_questions_prompt(self, question: str, answer: str) -> List[LLMMessage]:
        """Build a small prompt to generate 3 short follow-up question suggestions."""
        system = (
            "You generate exactly 3 short, relevant follow-up questions a user might ask next, "
            "based on the prior question and answer. Return ONLY a JSON array of 3 strings, "
            "no other text."
        )
        user = f"Previous question: {question}\nPrevious answer: {answer}\n\nGenerate 3 follow-up questions."

        return [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user)]


# Global instance
prompt_builder = PromptBuilder()
