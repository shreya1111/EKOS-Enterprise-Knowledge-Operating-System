"""API routes for document chunks."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional

from api.dependencies import get_db, get_current_user, require_organization
from services.document_service import document_service
from models.schemas import ChunkListResponse, ChunkResponse
from utils import logger


router = APIRouter(prefix="/documents", tags=["chunks"])


@router.get("/{document_id}/chunks", response_model=ChunkListResponse)
async def get_document_chunks(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization)
):
    """
    Get chunks for a document.
    
    Args:
        document_id: Document ID
        page: Page number
        page_size: Items per page
        
    Returns:
        List of document chunks
    """
    try:
        result = document_service.get_document_chunks(
            db=db,
            document_id=document_id,
            organization_id=organization_id,
            page=page,
            page_size=page_size
        )
        
        return result
    
    except ValueError as e:
        logger.warning("Document not found", document_id=document_id, error=str(e))
        raise HTTPException(status_code=404, detail=str(e))
    
    except Exception as e:
        logger.error("Failed to get document chunks",
                    document_id=document_id,
                    error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve chunks")


@router.get("/{document_id}/chunks/{chunk_id}", response_model=ChunkResponse)
async def get_chunk(
    document_id: str,
    chunk_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization)
):
    """
    Get a specific chunk by ID.
    
    Args:
        document_id: Document ID
        chunk_id: Chunk ID
        
    Returns:
        Chunk details
    """
    from models import DocumentChunk
    
    try:
        # Verify document belongs to organization
        document = document_service.get_document(db, document_id, organization_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Get chunk
        chunk = db.query(DocumentChunk).filter(
            DocumentChunk.id == chunk_id,
            DocumentChunk.document_id == document_id
        ).first()
        
        if not chunk:
            raise HTTPException(status_code=404, detail="Chunk not found")
        
        return ChunkResponse.from_orm(chunk)
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error("Failed to get chunk",
                    document_id=document_id,
                    chunk_id=chunk_id,
                    error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve chunk")


@router.delete("/{document_id}/chunks")
async def delete_document_chunks(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization)
):
    """
    Delete all chunks for a document.
    
    Args:
        document_id: Document ID
        
    Returns:
        Success message
    """
    from models import DocumentChunk
    from ingestion.vectordb import vector_crud
    
    try:
        # Verify document belongs to organization
        document = document_service.get_document(db, document_id, organization_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Delete embeddings from vector DB
        vector_crud.delete_document_embeddings(
            db=db,
            document_id=document_id,
            organization_id=organization_id
        )
        
        # Delete chunks from PostgreSQL
        deleted_count = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).delete()
        
        db.commit()
        
        logger.info("Document chunks deleted",
                   document_id=document_id,
                   count=deleted_count)
        
        return {
            'success': True,
            'message': f"Deleted {deleted_count} chunks",
            'count': deleted_count
        }
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error("Failed to delete chunks",
                    document_id=document_id,
                    error=str(e))
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to delete chunks")


@router.post("/{document_id}/reindex")
async def reindex_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization)
):
    """
    Reindex document (re-chunk and re-embed).
    
    Args:
        document_id: Document ID
        
    Returns:
        Job ID
    """
    try:
        # Verify document belongs to organization
        document = document_service.get_document(db, document_id, organization_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Delete existing chunks and embeddings
        from ingestion.vectordb import vector_crud
        vector_crud.delete_document_embeddings(
            db=db,
            document_id=document_id,
            organization_id=organization_id
        )
        
        from models import DocumentChunk
        db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).delete()
        
        db.commit()
        
        # Queue for reprocessing
        job_id = await document_service.reprocess_document(
            db=db,
            document_id=document_id,
            organization_id=organization_id
        )
        
        logger.info("Document queued for reindexing",
                   document_id=document_id,
                   job_id=job_id)
        
        return {
            'success': True,
            'message': 'Document queued for reindexing',
            'job_id': job_id,
            'document_id': document_id
        }
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error("Failed to reindex document",
                    document_id=document_id,
                    error=str(e))
        raise HTTPException(status_code=500, detail="Failed to reindex document")
