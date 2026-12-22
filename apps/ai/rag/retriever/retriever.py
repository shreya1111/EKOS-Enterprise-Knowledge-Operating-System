"""Top-level retrieval orchestrator.

Pipeline: Query Cleaning -> Query Classification -> Query Expansion ->
Metadata Extraction -> Hybrid Retrieval -> Reranking -> (returns ranked chunks)

This is the single entry point used by both the `/search` REST endpoint and
the chat/RAG pipeline (`rag/llm` + `rag/prompt` consume its output).
"""
from typing import List, Optional
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from rag.models import MetadataFilters, SearchMode, SearchResultItem, QueryIntent
from rag.retriever.query_processor import query_processor
from rag.retriever.query_classifier import query_classifier
from rag.search.hybrid_search import hybrid_search_engine
from rag.reranker import reranker
from rag.cache import query_cache
from utils import logger, settings


@dataclass
class RetrievalResult:
    """Result of a full retrieval pipeline run."""
    results: List[SearchResultItem]
    intent: QueryIntent
    cleaned_query: str
    applied_filters: MetadataFilters = field(default_factory=MetadataFilters)
    from_cache: bool = False


class Retriever:
    """Orchestrates the full query-to-ranked-chunks pipeline."""

    async def retrieve(
        self,
        db: Session,
        organization_id: str,
        raw_query: str,
        mode: SearchMode = SearchMode.HYBRID,
        top_k: Optional[int] = None,
        final_k: Optional[int] = None,
        filters: Optional[MetadataFilters] = None,
        rerank: bool = True,
        vector_weight: Optional[float] = None,
        bm25_weight: Optional[float] = None,
        has_conversation_history: bool = False,
        use_cache: bool = True,
    ) -> RetrievalResult:
        """Run the full retrieval pipeline and return ranked, cited-ready chunks."""
        top_k = top_k or settings.search_top_k
        final_k = final_k or settings.search_final_k

        # 1. Clean + expand query
        cleaned_query = query_processor.process(raw_query, expand=True)

        # 2. Classify intent (cheap, rule-based)
        intent = query_classifier.classify(raw_query, has_conversation_history=has_conversation_history)
        multiplier = query_classifier.suggest_top_k_multiplier(intent)
        effective_final_k = max(1, int(final_k * multiplier))

        # 3. Merge heuristic metadata hints with explicit client filters
        #    (explicit filters always win on conflicting fields).
        hints = query_processor.extract_metadata_hints(raw_query)
        merged_filters = self._merge_filters(hints, filters)

        # 4. Try cache (only for stateless, filter-qualified searches)
        cache_key_filters = merged_filters.dict() if merged_filters else None

        if use_cache and settings.rag_cache_enabled:
            cached = await query_cache.get(
                organization_id=organization_id,
                query=cleaned_query,
                mode=mode.value,
                top_k=effective_final_k,
                filters=cache_key_filters,
            )
            if cached is not None:
                try:
                    results = [SearchResultItem(**item) for item in cached]
                    return RetrievalResult(
                        results=results,
                        intent=intent,
                        cleaned_query=cleaned_query,
                        applied_filters=merged_filters,
                        from_cache=True,
                    )
                except Exception as e:
                    logger.warning("Failed to deserialize cached search results", error=str(e))

        # 5. Hybrid retrieval
        results = await hybrid_search_engine.search(
            db=db,
            organization_id=organization_id,
            query=cleaned_query,
            mode=mode,
            top_k=top_k,
            final_k=top_k if rerank else effective_final_k,  # keep more candidates if reranking
            filters=merged_filters,
            vector_weight=vector_weight,
            bm25_weight=bm25_weight,
        )

        # 6. Reranking
        if rerank and results:
            results = await reranker.rerank(query=cleaned_query, results=results, top_k=effective_final_k)
        else:
            results = results[:effective_final_k]

        # 7. Cache results
        if use_cache and settings.rag_cache_enabled and results:
            await query_cache.set(
                organization_id=organization_id,
                query=cleaned_query,
                mode=mode.value,
                top_k=effective_final_k,
                value=[r.dict() for r in results],
                filters=cache_key_filters,
            )

        return RetrievalResult(
            results=results,
            intent=intent,
            cleaned_query=cleaned_query,
            applied_filters=merged_filters,
            from_cache=False,
        )

    @staticmethod
    def _merge_filters(
        hints: MetadataFilters, explicit: Optional[MetadataFilters]
    ) -> Optional[MetadataFilters]:
        """Merge heuristic query hints with explicit filters (explicit wins)."""
        if explicit is None:
            return hints if not hints.is_empty() else None

        merged = explicit.copy(deep=True)

        if merged.department is None and hints.department:
            merged.department = hints.department

        if merged.document_type is None and hints.document_type:
            merged.document_type = hints.document_type

        return merged


# Global instance
retriever = Retriever()
