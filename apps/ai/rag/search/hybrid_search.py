"""Hybrid search engine: weighted fusion of vector (semantic) and BM25 (keyword) search.

Pipeline:
    1. Run vector search and BM25 search concurrently (top_k candidates each).
    2. Normalize scores to [0, 1] within each result set.
    3. Fuse via configurable weighted sum: hybrid_score = w_v * vector + w_b * bm25.
    4. Deduplicate by chunk_id (keep highest score).
    5. Enrich with parent Document metadata (title, author, department, etc).
    6. Apply post-retrieval metadata filters not present in vector store.
    7. Sort and truncate to final_k.
"""
from typing import List, Optional, Dict
import asyncio
import time

from sqlalchemy.orm import Session

from models import Document, DocumentChunk
from rag.models import MetadataFilters, SearchMode, SearchResultItem
from rag.search.bm25_search import bm25_search
from rag.search.vector_search import vector_search
from rag.search.metadata_filter import metadata_filter_builder
from utils import logger, settings


def _normalize_scores(scores: Dict[str, float]) -> Dict[str, float]:
    """Min-max normalize a dict of scores to [0, 1]. Returns empty dict unchanged."""
    if not scores:
        return {}

    values = list(scores.values())
    lo, hi = min(values), max(values)

    if hi - lo < 1e-9:
        # All scores equal; assign 1.0 to avoid dividing by zero
        return {k: 1.0 for k in scores}

    return {k: (v - lo) / (hi - lo) for k, v in scores.items()}


class HybridSearchEngine:
    """Combines vector search and BM25 keyword search with weighted score fusion."""

    async def search(
        self,
        db: Session,
        organization_id: str,
        query: str,
        mode: SearchMode = SearchMode.HYBRID,
        top_k: int = 40,
        final_k: int = 10,
        filters: Optional[MetadataFilters] = None,
        vector_weight: Optional[float] = None,
        bm25_weight: Optional[float] = None,
    ) -> List[SearchResultItem]:
        """Run the configured search mode and return ranked, enriched results."""
        start = time.perf_counter()

        vector_weight = vector_weight if vector_weight is not None else settings.hybrid_vector_weight
        bm25_weight = bm25_weight if bm25_weight is not None else settings.hybrid_bm25_weight

        vector_results = []
        bm25_results = []

        if mode in (SearchMode.SEMANTIC, SearchMode.HYBRID):
            vector_results = await vector_search.search(
                organization_id=organization_id,
                query=query,
                top_k=top_k,
                filters=filters,
            )

        if mode in (SearchMode.KEYWORD, SearchMode.HYBRID):
            # Run BM25 (sync, CPU-bound) in a thread to avoid blocking the loop
            loop = asyncio.get_event_loop()
            bm25_results = await loop.run_in_executor(
                None,
                lambda: bm25_search.search(db=db, organization_id=organization_id, query=query, top_k=top_k),
            )

        # Build score maps
        vector_scores = {r.chunk_id: r.score for r in vector_results}
        bm25_raw_scores = {chunk_id: score for chunk_id, score in bm25_results}

        norm_vector = _normalize_scores(vector_scores)
        norm_bm25 = _normalize_scores(bm25_raw_scores)

        # Union of all candidate chunk ids
        all_chunk_ids = set(norm_vector.keys()) | set(norm_bm25.keys())

        if not all_chunk_ids:
            return []

        # Fuse scores
        fused: Dict[str, Dict[str, float]] = {}
        for chunk_id in all_chunk_ids:
            v = norm_vector.get(chunk_id, 0.0)
            b = norm_bm25.get(chunk_id, 0.0)

            if mode == SearchMode.SEMANTIC:
                hybrid_score = v
            elif mode == SearchMode.KEYWORD:
                hybrid_score = b
            else:
                hybrid_score = (vector_weight * v) + (bm25_weight * b)

            fused[chunk_id] = {
                "vector_score": vector_scores.get(chunk_id),
                "bm25_score": bm25_raw_scores.get(chunk_id),
                "hybrid_score": hybrid_score,
            }

        # Build a lookup for chunk text/metadata from vector results (preferred,
        # already has chunk text) or fall back to DB for BM25-only hits.
        chunk_text_lookup = {r.chunk_id: (r.chunk_text, r.metadata) for r in vector_results}

        missing_chunk_ids = [cid for cid in all_chunk_ids if cid not in chunk_text_lookup]

        db_chunks_by_id: Dict[str, DocumentChunk] = {}
        if missing_chunk_ids:
            rows = db.query(DocumentChunk).filter(DocumentChunk.id.in_(missing_chunk_ids)).all()
            db_chunks_by_id = {row.id: row for row in rows}

        # Collect document_ids to fetch parent Document metadata in one query
        document_ids = set()
        for cid in all_chunk_ids:
            if cid in chunk_text_lookup:
                document_ids.add(chunk_text_lookup[cid][1].get("document_id"))
            elif cid in db_chunks_by_id:
                document_ids.add(db_chunks_by_id[cid].document_id)

        document_ids.discard(None)

        documents_by_id: Dict[str, Document] = {}
        if document_ids:
            doc_rows = db.query(Document).filter(
                Document.id.in_(document_ids),
                Document.organization_id == organization_id,
                Document.deleted_at.is_(None),
            ).all()
            documents_by_id = {d.id: d for d in doc_rows}

        # Build final result items
        items: List[SearchResultItem] = []

        for chunk_id in all_chunk_ids:
            scores = fused[chunk_id]

            if chunk_id in chunk_text_lookup:
                chunk_text, metadata = chunk_text_lookup[chunk_id]
                document_id = metadata.get("document_id", "")
                page_number = metadata.get("page_number") or None
                section = metadata.get("section") or None
                heading = metadata.get("heading") or None
            elif chunk_id in db_chunks_by_id:
                chunk_row = db_chunks_by_id[chunk_id]
                chunk_text = chunk_row.chunk_text
                document_id = chunk_row.document_id
                page_number = chunk_row.page_number
                section = chunk_row.section
                heading = chunk_row.heading
            else:
                continue

            document = documents_by_id.get(document_id)

            # Enforce organization isolation: skip chunks whose parent document
            # could not be resolved within this organization (defensive check).
            if document is None:
                continue

            if not metadata_filter_builder.matches_document_filters(
                filters=filters,
                document_department=document.department,
                document_author=document.author,
                document_type=document.document_type.value if document.document_type else None,
                security_classification=(
                    document.security_classification.value if document.security_classification else None
                ),
                document_tags=document.topics,
                document_created_at=document.created_at,
            ):
                continue

            items.append(
                SearchResultItem(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    document_title=document.title or document.original_filename,
                    document_filename=document.original_filename,
                    document_type=document.document_type.value if document.document_type else None,
                    chunk_text=chunk_text,
                    page_number=page_number,
                    section=section,
                    heading=heading,
                    vector_score=scores["vector_score"],
                    bm25_score=scores["bm25_score"],
                    hybrid_score=scores["hybrid_score"],
                    final_score=scores["hybrid_score"],
                    department=document.department,
                    author=document.author,
                    tags=document.topics,
                    security_classification=(
                        document.security_classification.value if document.security_classification else None
                    ),
                    document_link=f"/api/v1/documents/{document_id}",
                )
            )

        items.sort(key=lambda x: x.final_score, reverse=True)
        top_items = items[:final_k]

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "Hybrid search completed",
            organization_id=organization_id,
            mode=mode.value,
            candidates=len(all_chunk_ids),
            returned=len(top_items),
            latency_ms=elapsed_ms,
        )

        return top_items


# Global instance
hybrid_search_engine = HybridSearchEngine()
