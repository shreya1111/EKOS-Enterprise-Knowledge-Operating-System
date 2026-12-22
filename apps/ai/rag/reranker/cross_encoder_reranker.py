"""Cross-encoder reranking using BAAI/bge-reranker-large (or any CrossEncoder model).

Reranking recomputes a more accurate relevance score for each (query, chunk)
pair using a cross-encoder, which is more precise than the bi-encoder cosine
similarity used in the initial vector retrieval, at the cost of being slower
(hence it's only applied to the top_k candidates, not the full corpus).

The model is lazily loaded on first use and can be disabled entirely via
`settings.reranker_enabled` for lightweight/dev environments.
"""
from typing import List, Optional
import asyncio
import threading

from rag.models import SearchResultItem
from utils import logger, settings


class CrossEncoderReranker:
    """Lazily-loaded cross-encoder reranker with graceful degradation."""

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or settings.reranker_model
        self.enabled = settings.reranker_enabled
        self._model = None
        self._load_lock = threading.Lock()
        self._load_failed = False

    def _ensure_loaded(self) -> bool:
        """Load the CrossEncoder model on first use. Returns True if usable."""
        if not self.enabled or self._load_failed:
            return False

        if self._model is not None:
            return True

        with self._load_lock:
            if self._model is not None:
                return True

            try:
                from sentence_transformers import CrossEncoder

                logger.info("Loading reranker model", model=self.model_name)
                self._model = CrossEncoder(
                    self.model_name,
                    device=settings.reranker_device,
                    max_length=512,
                )
                logger.info("Reranker model loaded", model=self.model_name)
                return True
            except Exception as e:
                logger.warning(
                    "Failed to load reranker model; reranking will be skipped",
                    model=self.model_name,
                    error=str(e),
                )
                self._load_failed = True
                return False

    async def rerank(
        self,
        query: str,
        results: List[SearchResultItem],
        top_k: Optional[int] = None,
    ) -> List[SearchResultItem]:
        """
        Rerank search results by cross-encoder relevance score.

        Falls back to returning the input order (with rerank_score=None) if the
        reranker is disabled or fails to load.
        """
        top_k = top_k or settings.reranker_top_k

        if not results:
            return results

        loop = asyncio.get_event_loop()
        loaded = await loop.run_in_executor(None, self._ensure_loaded)

        if not loaded:
            return results[:top_k]

        pairs = [(query, r.chunk_text) for r in results]

        try:
            scores = await loop.run_in_executor(
                None,
                lambda: self._model.predict(pairs, batch_size=settings.reranker_batch_size),
            )
        except Exception as e:
            logger.error("Reranker inference failed; falling back to original order", error=str(e))
            return results[:top_k]

        for result, score in zip(results, scores):
            result.rerank_score = float(score)
            result.final_score = float(score)

        results.sort(key=lambda r: r.final_score, reverse=True)
        return results[:top_k]


# Global instance
reranker = CrossEncoderReranker()
