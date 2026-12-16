"""API routes for embeddings and vector operations."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List

from api.dependencies import get_db, get_current_user, require_organization
from services.document_service import document_service
from ingestion.vectordb import vector_crud, collection_manager
from ingestion.embeddings import embedding_service
from utils import logger


router = APIRouter(tags=["embeddings"])


class EmbeddingStatsResponse(BaseModel):
    """Embedding statistics response."""
    document_id: str
    total_chunks: int
    embedded_chunks: int
    embedding_records: int
    completion_rate: float
    model: Optional[str] = None
    dimension: Optional[int] = None


class VectorCollectionResponse(BaseModel):
    """Vector collection response."""
    collection_name: str
    organization_id: str
    count: int
    metadata: dict


class SimilaritySearchRequest(BaseModel):
    """Similarity search request."""
    query_text: str
    n_results: int = 10
    document_id: Optional[str] = None


class SimilaritySearchResult(BaseModel):
    """Similarity search result."""
    chunk_id: str
    document_id: str
    chunk_text: str
    distance: float
    metadata: dict


@router.get("/documents/{document_id}/embeddings", response_model=EmbeddingStatsResponse)
async def get_document_embeddings(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization)
):
    """
    Get embedding statistics for a document.
    
    Args:
        document_id: Document ID
        
    Returns:
        Embedding statistics
    """
    try:
        # Verify document belongs to organization
        document = document_service.get_document(db, document_id, organization_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Get embedding stats
        stats = vector_crud.get_document_embedding_stats(
            db=db,
            document_id=document_id,
            organization_id=organization_id
        )
        
        return EmbeddingStatsResponse(
            **stats,
            model=document.embedding_model,
            dimension=document.embedding_dimension
        )
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error("Failed to get embedding stats",
                    document_id=document_id,
                    error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve embedding statistics")


@router.get("/vector/collections", response_model=List[VectorCollectionResponse])
async def list_vector_collections(
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization)
):
    """
    List vector collections.
    
    Returns:
        List of vector collections
    """
    try:
        collections = collection_manager.list_organization_collections()
        
        # Filter by organization
        org_collections = [
            VectorCollectionResponse(**col)
            for col in collections
            if col['organization_id'] == organization_id
        ]
        
        return org_collections
    
    except Exception as e:
        logger.error("Failed to list vector collections", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to list collections")


@router.get("/vector/collections/{organization_id}/stats")
async def get_collection_stats(
    organization_id: str,
    current_user: dict = Depends(get_current_user),
    required_org_id: str = Depends(require_organization)
):
    """
    Get statistics for organization's vector collection.
    
    Args:
        organization_id: Organization ID
        
    Returns:
        Collection statistics
    """
    # Verify user has access to this organization
    if organization_id != required_org_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    try:
        stats = collection_manager.get_collection_stats(organization_id)
        
        return stats
    
    except Exception as e:
        logger.error("Failed to get collection stats",
                    organization_id=organization_id,
                    error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve statistics")


@router.post("/vector/search", response_model=List[SimilaritySearchResult])
async def similarity_search(
    request: SimilaritySearchRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization)
):
    """
    Perform similarity search across documents.
    
    Args:
        request: Search request with query text
        
    Returns:
        List of similar chunks
    """
    try:
        # Generate query embedding
        query_embedding = embedding_service.generate_embedding(
            text=request.query_text,
            use_cache=True,
            normalize=True
        )
        
        # Search vector database
        results = vector_crud.query_similar_chunks(
            organization_id=organization_id,
            query_embedding=query_embedding,
            n_results=request.n_results,
            document_id=request.document_id
        )
        
        # Format results
        formatted_results = []
        
        if results and 'ids' in results and results['ids']:
            ids = results['ids'][0]
            distances = results['distances'][0] if 'distances' in results else [0] * len(ids)
            documents = results['documents'][0] if 'documents' in results else [''] * len(ids)
            metadatas = results['metadatas'][0] if 'metadatas' in results else [{}] * len(ids)
            
            for chunk_id, distance, doc_text, metadata in zip(ids, distances, documents, metadatas):
                formatted_results.append(
                    SimilaritySearchResult(
                        chunk_id=metadata.get('chunk_id', ''),
                        document_id=metadata.get('document_id', ''),
                        chunk_text=doc_text,
                        distance=float(distance),
                        metadata=metadata
                    )
                )
        
        logger.info("Similarity search completed",
                   organization_id=organization_id,
                   query_length=len(request.query_text),
                   results_count=len(formatted_results))
        
        return formatted_results
    
    except Exception as e:
        logger.error("Similarity search failed", error=str(e))
        raise HTTPException(status_code=500, detail="Similarity search failed")


@router.get("/embedding/model-info")
async def get_embedding_model_info(
    current_user: dict = Depends(get_current_user)
):
    """
    Get embedding model information.
    
    Returns:
        Model information and statistics
    """
    try:
        info = embedding_service.get_model_info()
        return info
    
    except Exception as e:
        logger.error("Failed to get model info", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve model information")
