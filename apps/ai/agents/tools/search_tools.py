"""RAG-backed tools: semantic search, metadata search, citation retrieval.

These wrap the EXISTING Phase 3 retrieval pipeline (`rag.retriever.retriever`,
`services.search_service`, `rag.citations.citation_engine`) rather than
reimplementing search -- per the task rules, Phase 4 must use Phase 3's RAG
search APIs/business logic for retrieval, not rebuild it.
"""
from typing import Optional
from sqlalchemy.orm import Session

from agents.tools.base import BaseTool
from agents.tools.registry import tool_registry
from rag.retriever import retriever
from rag.citations import citation_engine
from rag.models import SearchMode


class SemanticSearchTool(BaseTool):
    """Hybrid (vector + BM25) semantic search over document chunks."""
    name = "semantic_search"
    description = "Search enterprise documents semantically (hybrid vector + keyword search) for information relevant to a query."

    async def _execute(self, organization_id: str, db: Session, query: str, top_k: int = 8, **kwargs):
        result = await retriever.retrieve(
            db=db, organization_id=organization_id, raw_query=query,
            mode=SearchMode.HYBRID, final_k=top_k, rerank=True,
        )
        return [r.dict() for r in result.results]

    def summarize(self, data) -> str:
        if not data:
            return "No relevant documents found"
        titles = ", ".join((d.get("document_title") or d.get("document_filename") or d["document_id"]) for d in data[:3])
        return f"Found {len(data)} relevant chunk(s) from: {titles}" + (" ..." if len(data) > 3 else "")


class MetadataSearchTool(BaseTool):
    """Document-level metadata search (filename/title/author/department)."""
    name = "metadata_search"
    description = "Search for documents by filename, title, author, or department metadata rather than semantic content."

    async def _execute(self, organization_id: str, db: Session, query: str, page: int = 1, page_size: int = 10, **kwargs):
        from services.search_service import search_service
        from rag.models import DocumentSearchRequest

        request = DocumentSearchRequest(query=query, page=page, page_size=page_size)
        documents, total, _ = search_service.search_documents(db, organization_id, request)
        return {
            "total": total,
            "documents": [
                {"id": d.id, "title": d.title, "filename": d.original_filename, "department": d.department}
                for d in documents
            ],
        }

    def summarize(self, data) -> str:
        if not data or not data.get("documents"):
            return "No matching documents found"
        return f"Found {data['total']} document(s) matching metadata search"


class CitationRetrievalTool(BaseTool):
    """Build numbered citations from a set of already-retrieved search results."""
    name = "citation_retrieval"
    description = "Build structured, numbered citations from retrieved document chunks for grounding an answer."

    async def _execute(self, organization_id: str, chunks: list, **kwargs):
        from rag.models import SearchResultItem
        results = [SearchResultItem(**c) if isinstance(c, dict) else c for c in chunks]
        citations = citation_engine.build_citations(results)
        return [c.dict() for c in citations]

    def summarize(self, data) -> str:
        return f"Built {len(data)} citation(s)"


tool_registry.register(SemanticSearchTool())
tool_registry.register(MetadataSearchTool())
tool_registry.register(CitationRetrievalTool())
