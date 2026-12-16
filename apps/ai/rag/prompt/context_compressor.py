"""Context compression: fits retrieved chunks into a token budget.

Strategy (cheap, deterministic, no extra LLM call):
    1. Sort chunks by final_score (already done by retriever).
    2. Greedily include chunks until the token budget is exhausted.
    3. If a chunk would overflow the budget, truncate it to the remaining
       token allowance rather than dropping it entirely (keeps the most
       relevant chunk's beginning, which usually carries the answer).
"""
from typing import List, Tuple

from rag.models import SearchResultItem
from ingestion.chunking.token_counter import token_counter
from utils import logger, settings


class ContextCompressor:
    """Fits ranked search results into a bounded token budget for the prompt."""

    def compress(
        self,
        results: List[SearchResultItem],
        max_tokens: int = None,
    ) -> Tuple[List[SearchResultItem], int]:
        """
        Truncate/select chunks to fit within max_tokens.

        Returns:
            (selected_results, total_tokens_used) -- selected_results have their
            chunk_text possibly truncated in place (on a shallow copy) and
            never mutates the caller's original objects.
        """
        max_tokens = max_tokens or settings.max_context_tokens

        if not settings.context_compression_enabled:
            return results, sum(token_counter.count_tokens(r.chunk_text) for r in results)

        selected: List[SearchResultItem] = []
        used_tokens = 0

        for result in results:
            chunk_tokens = token_counter.count_tokens(result.chunk_text)
            remaining = max_tokens - used_tokens

            if remaining <= 0:
                break

            if chunk_tokens <= remaining:
                selected.append(result)
                used_tokens += chunk_tokens
            else:
                # Truncate this chunk to fit remaining budget, then stop.
                truncated_text = token_counter.truncate_to_tokens(result.chunk_text, remaining)
                truncated_copy = result.copy(update={"chunk_text": truncated_text})
                selected.append(truncated_copy)
                used_tokens += remaining
                break

        logger.info(
            "Context compressed",
            input_chunks=len(results),
            selected_chunks=len(selected),
            tokens_used=used_tokens,
            budget=max_tokens,
        )

        return selected, used_tokens


# Global instance
context_compressor = ContextCompressor()
