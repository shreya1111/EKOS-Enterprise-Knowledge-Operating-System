"""Vector (semantic) search wrapper around ChromaDB + BAAI/bge embeddings.

Wraps the existing synchronous `embedding_service` and `vector_crud` from
Phase 2 ingestion, executed in a thread pool so it can be awaited from async
FastAPI route handlers without blocking the event loop.
"""
from typing import List, Optional, Dict, Any, Tuple
import asyncio

from ingestion.embeddings import embedding_service
from ingestion.vectordb import vector_crud
from rag.models import MetadataFilters
from rag.search.metadata_filter import metadata_filter_builder
from utils import logger, settings


class VectorSearchResult:
    """A single vector search hit."""

    __slots__ = ("chunk_id", "document_id", "chunk_text", "distance", "score", "metadata")

    def __init__(self, chunk_id: str, document_id: str, chunk_text: str, distance: float, metadata: Dict[str, Any]):
        self.chunk_id = chunk_id
        self.document_id = document_id
        self.chunk_text = chunk_text
        self.distance = distance
        # Convert distance (cosine distance, lower is better) into a similarity
        # score in [0, 1] (higher is better) for fusion with BM25 scores.
        self.score = max(0.0, 1.0 - distance)
        self.metadata = metadata


class VectorSearch:
    """Semantic search over an organization's ChromaDB collection."""

    async def search(
        self,
        organization_id: str,
        query: str,
        top_k: int = 40,
        filters: Optional[MetadataFilters] = None,
        document_id: Optional[str] = None,
    ) -> List[VectorSearchResult]:
        """Embed the query and retrieve the top_k most similar chunks."""
        loop = asyncio.get_event_loop()

        try:
            query_embedding = await loop.run_in_executor(
                None,
                lambda: embedding_service.generate_embedding(text=query, use_cache=True, normalize=True),
            )
        except Exception as e:
            logger.error("Failed to generate query embedding", error=str(e))
            return []

        where = metadata_filter_builder.build_chroma_where(
            organization_id=organization_id,
            filters=filters,
            document_id=document_id,
        )

        try:
            raw_results = await loop.run_in_executor(
                None,
                lambda: vector_crud.query_similar_chunks(
                    organization_id=organization_id,
                    query_embedding=query_embedding,
                    n_results=top_k,
                    document_id=None,  # already folded into `where` above
                    metadata_filter=where if where else None,
                ),
            )
        except Exception as e:
            logger.error("Vector search failed", organization_id=organization_id, error=str(e))
            return []

        return self._format_results(raw_results)

    async def search_by_embedding(
        self,
        organization_id: str,
        query_embedding,
        top_k: int = 5,
        exclude_document_id: Optional[str] = None,
    ) -> List[VectorSearchResult]:
        """Find chunks similar to a given embedding vector (used for 'similar documents')."""
        loop = asyncio.get_event_loop()

        where: Dict[str, Any] = {"organization_id": {"$eq": organization_id}}

        try:
            raw_results = await loop.run_in_executor(
                None,
                lambda: vector_crud.query_similar_chunks(
                    organization_id=organization_id,
                    query_embedding=query_embedding,
                    n_results=top_k * 3 if exclude_document_id else top_k,
                    metadata_filter=where,
                ),
            )
        except Exception as e:
            logger.error("Vector similarity search failed", organization_id=organization_id, error=str(e))
            return []

        results = self._format_results(raw_results)

        if exclude_document_id:
            results = [r for r in results if r.document_id != exclude_document_id]

        return results[:top_k]

    @staticmethod
    def _format_results(raw_results: Dict) -> List[VectorSearchResult]:
        formatted: List[VectorSearchResult] = []

        if not raw_results or "ids" not in raw_results or not raw_results["ids"]:
            return formatted

        ids = raw_results["ids"][0]
        distances = raw_results.get("distances", [[]])[0] if raw_results.get("distances") else [0.0] * len(ids)
        documents = raw_results.get("documents", [[]])[0] if raw_results.get("documents") else [""] * len(ids)
        metadatas = raw_results.get("metadatas", [[]])[0] if raw_results.get("metadatas") else [{}] * len(ids)

        for vector_id, distance, doc_text, metadata in zip(ids, distances, documents, metadatas):
            chunk_id = metadata.get("chunk_id", vector_id)
            document_id = metadata.get("document_id", "")

            formatted.append(
                VectorSearchResult(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    chunk_text=doc_text,
                    distance=float(distance),
                    metadata=metadata,
                )
            )

        return formatted


# Global instance
vector_search = VectorSearch()
