"""Enterprise search API routes (Phase 3)."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import Optional, List

from api.dependencies import get_db, get_current_user, require_organization
from services.search_service import search_service
from rag.models import (
    SearchRequest, SearchResponse, DocumentSearchRequest, SimilarDocumentsRequest,
)
from models.schemas import DocumentResponse
from rag.cache import rate_limiter
from utils import logger, settings

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """
    Enterprise search: hybrid (vector + BM25) semantic search over document
    chunks with metadata filtering and cross-encoder reranking.
    """
    allowed = await rate_limiter.is_allowed(
        bucket="search", identifier=f"{organization_id}:{current_user['user_id']}",
        limit_per_minute=settings.search_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Search rate limit exceeded")

    try:
        result = await search_service.search(
            db=db,
            organization_id=organization_id,
            user_id=current_user["user_id"],
            query=request.query,
            mode=request.mode,
            top_k=request.top_k,
            filters=request.filters,
            rerank=request.rerank,
            vector_weight=request.vector_weight,
            bm25_weight=request.bm25_weight,
        )
        return result

    except Exception as e:
        logger.error("Search failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Search failed")


@router.get("/documents/search")
async def search_documents(
    query: str = Query(..., min_length=1, max_length=500),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    department: Optional[List[str]] = Query(None),
    author: Optional[List[str]] = Query(None),
    document_type: Optional[List[str]] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """
    Document-level search (filename, title, author, department) -- distinct
    from semantic chunk search; used for 'jump to document' style lookups.
    """
    from rag.models import MetadataFilters

    filters = None
    if department or author or document_type:
        filters = MetadataFilters(department=department, author=author, document_type=document_type)

    request = DocumentSearchRequest(query=query, page=page, page_size=page_size, filters=filters)

    try:
        documents, total, total_pages = search_service.search_documents(db, organization_id, request)

        return {
            "documents": [DocumentResponse.from_orm(d) for d in documents],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    except Exception as e:
        logger.error("Document search failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Document search failed")


@router.get("/documents/similar")
async def get_similar_documents(
    document_id: str = Query(...),
    top_k: int = Query(5, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Find documents similar to a given document, using its embedding representation."""
    try:
        similar = await search_service.find_similar_documents(
            db=db, organization_id=organization_id, document_id=document_id, top_k=top_k
        )

        return {
            "document_id": document_id,
            "similar_documents": [
                {
                    "document": DocumentResponse.from_orm(item["document"]),
                    "similarity_score": item["similarity_score"],
                }
                for item in similar
            ],
        }

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    except Exception as e:
        logger.error("Similar documents search failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Similar documents search failed")
