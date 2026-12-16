"""Document API routes."""
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
from datetime import datetime

from models import get_db, Document, ProcessingStatus
from models.schemas import (
    DocumentUploadResponse,
    DocumentResponse,
    DocumentListResponse,
    ProcessingStatusResponse,
    ChunkListResponse,
    DocumentMetadataResponse,
    SuccessResponse
)
from api.dependencies import get_current_user, get_organization_id
from services.document_service import document_service
from utils import logger

router = APIRouter()


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id)
):
    """Upload a document for processing."""
    try:
        logger.info(
            "Document upload started",
            filename=file.filename,
            user_id=current_user["user_id"],
            organization_id=organization_id
        )
        
        # Upload and process document
        document = await document_service.upload_document(
            file=file,
            organization_id=organization_id,
            user_id=current_user["user_id"],
            db=db
        )
        
        return DocumentUploadResponse(
            document_id=document.id,
            filename=document.filename,
            file_size=document.file_size,
            status=document.processing_status,
            message="Document uploaded successfully and queued for processing"
        )
        
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid file type, size or contents") from exc
    except Exception as e:
        logger.error("Document upload failed", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload document"
        )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None),
    document_type: Optional[str] = Query(None)
):
    """List documents with pagination and filters."""
    try:
        result = await document_service.list_documents(
            db=db,
            organization_id=organization_id,
            page=page,
            page_size=page_size,
            status_filter=status_filter,
            document_type=document_type
        )
        
        return result
        
    except Exception as e:
        logger.error("Failed to list documents", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id)
):
    """Get document details."""
    document = document_service.get_document(
        db=db,
        document_id=document_id,
        organization_id=organization_id
    )
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    return document


@router.delete("/{document_id}", response_model=SuccessResponse)
async def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id)
):
    """Delete a document."""
    try:
        success = await document_service.delete_document(
            db=db,
            document_id=document_id,
            organization_id=organization_id,
            user_id=current_user["user_id"]
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
        
        return SuccessResponse(
            success=True,
            message="Document deleted successfully"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to delete document", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{document_id}/status", response_model=ProcessingStatusResponse)
async def get_processing_status(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id)
):
    """Get document processing status."""
    status_info = document_service.get_processing_status(
        db=db,
        document_id=document_id,
        organization_id=organization_id
    )
    
    if not status_info:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    return status_info


@router.post("/{document_id}/reprocess", response_model=SuccessResponse)
async def reprocess_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id)
):
    """Reprocess a document."""
    try:
        job_id = await document_service.reprocess_document(
            db=db,
            document_id=document_id,
            organization_id=organization_id
        )
        
        return SuccessResponse(
            success=True,
            message="Document queued for reprocessing",
            data={"job_id": job_id}
        )
        
    except Exception as e:
        logger.error("Failed to reprocess document", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{document_id}/chunks", response_model=ChunkListResponse)
async def get_document_chunks(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100)
):
    """Get document chunks."""
    result = document_service.get_document_chunks(
        db=db,
        document_id=document_id,
        organization_id=organization_id,
        page=page,
        page_size=page_size
    )
    
    return result


@router.get("/{document_id}/metadata", response_model=DocumentMetadataResponse)
async def get_document_metadata(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(get_organization_id)
):
    """Get document metadata."""
    metadata = document_service.get_document_metadata(
        db=db,
        document_id=document_id,
        organization_id=organization_id
    )
    
    if metadata is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    return metadata
