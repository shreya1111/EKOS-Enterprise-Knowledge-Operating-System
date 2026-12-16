"""Search service: orchestrates the retriever for the /search REST endpoints
and provides document-level (metadata) search and similar-document lookup.
"""
from typing import Optional
import math
import time
import uuid

from sqlalchemy.orm import Session
from sqlalchemy import or_

from models import Document, DocumentChunk, SearchQueryLog
from rag.models import (
    MetadataFilters, SearchMode, SearchResponse, SearchResultItem,
    DocumentSearchRequest,
)
from rag.retriever import retriever
from rag.search.vector_search import vector_search
from ingestion.embeddings import embedding_service
from utils import logger


class SearchService:
    """Business logic for enterprise search endpoints."""

    async def search(
        self,
        db: Session,
        organization_id: str,
        user_id: str,
        query: str,
        mode: SearchMode,
        top_k: int,
        filters: Optional[MetadataFilters],
        rerank: bool,
        vector_weight: Optional[float] = None,
        bm25_weight: Optional[float] = None,
    ) -> SearchResponse:
        """Run the hybrid/semantic/keyword search pipeline and log the query."""
        start = time.perf_counter()

        result = await retriever.retrieve(
            db=db,
            organization_id=organization_id,
            raw_query=query,
            mode=mode,
            final_k=top_k,
            filters=filters,
            rerank=rerank,
            vector_weight=vector_weight,
            bm25_weight=bm25_weight,
        )

        latency_ms = int((time.perf_counter() - start) * 1000)

        self._log_query(
            db, organization_id, user_id, query, "search", result.intent.value,
            filters.dict() if filters else None, len(result.results), latency_ms,
        )

        return SearchResponse(
            query=query,
            mode=mode,
            results=result.results,
            total_results=len(result.results),
            latency_ms=latency_ms,
            intent=result.intent,
            applied_filters=result.applied_filters,
        )

    def search_documents(
        self,
        db: Session,
        organization_id: str,
        request: DocumentSearchRequest,
    ):
        """
        Document-level (not chunk-level) search: matches against filename,
        title, author, department -- used for the 'jump to document' search
        experience distinct from semantic Q&A search.
        """
        like_pattern = f"%{request.query.strip()}%"

        query = db.query(Document).filter(
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None),
            or_(
                Document.title.ilike(like_pattern),
                Document.original_filename.ilike(like_pattern),
                Document.author.ilike(like_pattern),
                Document.department.ilike(like_pattern),
            ),
        )

        if request.filters:
            if request.filters.department:
                query = query.filter(Document.department.in_(request.filters.department))
            if request.filters.author:
                query = query.filter(Document.author.in_(request.filters.author))
            if request.filters.document_type:
                query = query.filter(Document.document_type.in_(request.filters.document_type))
            if request.filters.security_classification:
                query = query.filter(
                    Document.security_classification.in_(request.filters.security_classification)
                )
            if request.filters.date_from:
                query = query.filter(Document.created_at >= request.filters.date_from)
            if request.filters.date_to:
                query = query.filter(Document.created_at <= request.filters.date_to)

        total = query.count()
        documents = query.order_by(Document.created_at.desc()).offset(
            (request.page - 1) * request.page_size
        ).limit(request.page_size).all()

        total_pages = math.ceil(total / request.page_size) if total > 0 else 0

        return documents, total, total_pages

    async def find_similar_documents(
        self,
        db: Session,
        organization_id: str,
        document_id: str,
        top_k: int = 5,
    ):
        """
        Find documents similar to a given document by averaging/using its
        chunk embeddings as query vectors against the org's collection.
        """
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None),
        ).first()

        if not document:
            raise ValueError("Document not found")

        # Use the document's title/first chunk text as a representative query,
        # since we don't persist a document-level centroid embedding in Phase 2.
        representative_chunk = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).order_by(DocumentChunk.chunk_index.asc()).first()

        representative_text = document.title or (
            representative_chunk.chunk_text if representative_chunk else document.original_filename
        )

        query_embedding = embedding_service.generate_embedding(representative_text, use_cache=True, normalize=True)

        results = await vector_search.search_by_embedding(
            organization_id=organization_id,
            query_embedding=query_embedding,
            top_k=top_k,
            exclude_document_id=document_id,
        )

        # Deduplicate by document_id, keeping the best-scoring chunk per document
        best_by_document = {}
        for r in results:
            if r.document_id not in best_by_document or r.score > best_by_document[r.document_id].score:
                best_by_document[r.document_id] = r

        similar_document_ids = sorted(best_by_document, key=lambda d: best_by_document[d].score, reverse=True)

        if not similar_document_ids:
            return []

        documents = db.query(Document).filter(
            Document.id.in_(similar_document_ids),
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None),
        ).all()

        documents_by_id = {d.id: d for d in documents}

        return [
            {
                "document": documents_by_id[doc_id],
                "similarity_score": round(best_by_document[doc_id].score, 4),
            }
            for doc_id in similar_document_ids
            if doc_id in documents_by_id
        ]

    def _log_query(
        self,
        db: Session,
        organization_id: str,
        user_id: str,
        query_text: str,
        query_type: str,
        intent: Optional[str],
        filters: Optional[dict],
        result_count: int,
        latency_ms: int,
    ):
        """Best-effort audit log write; never raises to the caller."""
        try:
            log = SearchQueryLog(
                id=str(uuid.uuid4()),
                organization_id=organization_id,
                user_id=user_id,
                query_text=query_text,
                query_type=query_type,
                intent=intent,
                filters=filters,
                result_count=result_count,
                latency_ms=latency_ms,
            )
            db.add(log)
            db.commit()
        except Exception as e:
            logger.warning("Failed to write search query log", error=str(e))
            db.rollback()


# Global instance
search_service = SearchService()
