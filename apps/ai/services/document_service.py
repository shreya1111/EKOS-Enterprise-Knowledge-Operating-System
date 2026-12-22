"""Document service for business logic."""
from fastapi import UploadFile
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional, List
import uuid
from datetime import datetime
import math

from models import (
    Document, DocumentChunk, DocumentMetadata, ProcessingJob, ProcessingStatus, AuditLog
)
from models.schemas import (
    DocumentListResponse, DocumentResponse, ProcessingStatusResponse,
    ChunkListResponse, ChunkResponse, DocumentMetadataResponse, MetadataKeyValue
)
from storage import storage_service
from utils import (
    logger, get_file_hash, get_mime_type, get_document_type,
    is_allowed_extension, sanitize_filename, settings
)


class DocumentService:
    """Service for document operations."""
    
    async def upload_document(
        self,
        file: UploadFile,
        organization_id: str,
        user_id: str,
        db: Session
    ) -> Document:
        """Upload and store document."""
        # Validate file
        if not file.filename:
            raise ValueError("Filename is required")
        
        if not is_allowed_extension(file.filename):
            raise ValueError(f"File type not allowed: {file.filename}")
        
        # Read file data
        file_data = await file.read(settings.max_upload_size + 1)
        if not file_data:
            raise ValueError("Empty document")
        file_size = len(file_data)
        
        if file_size > settings.max_upload_size:
            raise ValueError(f"File size exceeds maximum limit of {settings.max_upload_size} bytes")
        
        # Reset file pointer for storage
        await file.seek(0)
        
        # Calculate hash for duplicate detection
        import hashlib
        file_hash = hashlib.sha256(file_data).hexdigest()
        
        # Check for duplicates
        existing = db.query(Document).filter(
            Document.file_hash == file_hash,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        ).first()
        
        if existing:
            logger.warning("Duplicate document detected", document_id=existing.id)
            return existing
        
        # Get file metadata
        mime_type = get_mime_type(file.filename)
        document_type = get_document_type(file.filename, mime_type)
        safe_filename = sanitize_filename(file.filename)
        
        # Save file to storage
        file_path = await storage_service.save_document(
            file_data=file_data,
            filename=safe_filename,
            organization_id=organization_id
        )
        
        # Determine if OCR is needed
        ocr_required = document_type in ['pdf', 'image'] or 'scan' in file.filename.lower()
        
        # Create document record
        document = Document(
            id=str(uuid.uuid4()),
            organization_id=organization_id,
            uploaded_by=user_id,
            filename=safe_filename,
            original_filename=file.filename,
            file_path=file_path,
            file_size=file_size,
            mime_type=mime_type,
            file_hash=file_hash,
            document_type=document_type,
            processing_status=ProcessingStatus.PENDING,
            ocr_required=ocr_required,
            ocr_completed=False
        )
        
        db.add(document)
        
        # Create processing job
        job = ProcessingJob(
            id=str(uuid.uuid4()),
            document_id=document.id,
            organization_id=organization_id,
            job_type="document_processing",
            status=ProcessingStatus.PENDING
        )
        
        db.add(job)
        
        # Create audit log
        audit = AuditLog(
            id=str(uuid.uuid4()),
            document_id=document.id,
            organization_id=organization_id,
            user_id=user_id,
            action="upload",
            resource="document",
            resource_id=document.id
        )
        
        db.add(audit)
        
        db.commit()
        db.refresh(document)
        
        # Queue Celery task for processing
        from workers.document_tasks import process_document_task
        task = process_document_task.delay(document.id)
        
        # Update job with task ID
        job.celery_task_id = task.id
        db.commit()
        
        logger.info("Document uploaded and queued for processing", 
                   document_id=document.id, 
                   filename=safe_filename,
                   task_id=task.id)
        
        return document
    
    async def list_documents(
        self,
        db: Session,
        organization_id: str,
        page: int = 1,
        page_size: int = 20,
        status_filter: Optional[str] = None,
        document_type: Optional[str] = None
    ) -> DocumentListResponse:
        """List documents with pagination."""
        query = db.query(Document).filter(
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        )
        
        if status_filter:
            query = query.filter(Document.processing_status == status_filter)
        
        if document_type:
            query = query.filter(Document.document_type == document_type)
        
        total = query.count()
        
        documents = query.order_by(Document.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        
        return DocumentListResponse(
            documents=[DocumentResponse.from_orm(doc) for doc in documents],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages
        )
    
    def get_document(
        self,
        db: Session,
        document_id: str,
        organization_id: str
    ) -> Optional[DocumentResponse]:
        """Get document by ID."""
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        ).first()
        
        if not document:
            return None
        
        return DocumentResponse.from_orm(document)
    
    async def delete_document(
        self,
        db: Session,
        document_id: str,
        organization_id: str,
        user_id: str
    ) -> bool:
        """Soft delete a document."""
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        ).first()
        
        if not document:
            return False
        
        # Soft delete
        document.deleted_at = datetime.utcnow()
        
        # Delete from storage
        await storage_service.delete_document(document.file_path)
        
        # Audit log
        audit = AuditLog(
            id=str(uuid.uuid4()),
            document_id=document.id,
            organization_id=organization_id,
            user_id=user_id,
            action="delete",
            resource="document",
            resource_id=document.id
        )
        
        db.add(audit)
        db.commit()
        
        logger.info("Document deleted", document_id=document_id)
        
        return True
    
    def get_processing_status(
        self,
        db: Session,
        document_id: str,
        organization_id: str
    ) -> Optional[ProcessingStatusResponse]:
        """Get document processing status."""
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        ).first()
        
        if not document:
            return None
        
        # Get latest job
        job = db.query(ProcessingJob).filter(
            ProcessingJob.document_id == document_id
        ).order_by(ProcessingJob.created_at.desc()).first()
        
        progress_percent = 0
        if document.processing_status == ProcessingStatus.COMPLETED:
            progress_percent = 100
        elif document.processing_status == ProcessingStatus.EMBEDDING:
            progress_percent = 75
        elif document.processing_status == ProcessingStatus.CHUNKING:
            progress_percent = 60
        elif document.processing_status == ProcessingStatus.PARSING:
            progress_percent = 40
        elif document.processing_status == ProcessingStatus.OCR_PROCESSING:
            progress_percent = 20
        elif document.processing_status == ProcessingStatus.PROCESSING:
            progress_percent = 10
        
        return ProcessingStatusResponse(
            document_id=document.id,
            status=document.processing_status,
            progress_percent=progress_percent,
            progress_message=job.progress_message if job else None,
            error_message=document.processing_error,
            started_at=document.processing_started_at,
            completed_at=document.processing_completed_at
        )
    
    async def reprocess_document(
        self,
        db: Session,
        document_id: str,
        organization_id: str
    ) -> str:
        """Queue document for reprocessing."""
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        ).first()
        
        if not document:
            raise ValueError("Document not found")
        
        # Reset status
        document.processing_status = ProcessingStatus.PENDING
        document.processing_error = None
        document.processing_attempts += 1
        
        # Create new job
        job = ProcessingJob(
            id=str(uuid.uuid4()),
            document_id=document.id,
            organization_id=organization_id,
            job_type="document_reprocessing",
            status=ProcessingStatus.PENDING
        )
        
        db.add(job)
        db.commit()
        
        # Queue Celery task for reprocessing
        from workers.document_tasks import reprocess_document_task
        task = reprocess_document_task.delay(document.id)
        
        job.celery_task_id = task.id
        db.commit()
        
        logger.info("Document queued for reprocessing", 
                   document_id=document.id,
                   task_id=task.id)
        
        return job.id
    
    def get_document_chunks(
        self,
        db: Session,
        document_id: str,
        organization_id: str,
        page: int = 1,
        page_size: int = 50
    ) -> ChunkListResponse:
        """Get document chunks with pagination."""
        # Verify document belongs to organization
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        ).first()
        
        if not document:
            raise ValueError("Document not found")
        
        query = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        )
        
        total = query.count()
        
        chunks = query.order_by(DocumentChunk.chunk_index).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        
        return ChunkListResponse(
            chunks=[ChunkResponse.from_orm(chunk) for chunk in chunks],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages
        )
    
    def get_document_metadata(
        self,
        db: Session,
        document_id: str,
        organization_id: str
    ) -> Optional[DocumentMetadataResponse]:
        """Get document metadata."""
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None)
        ).first()
        
        if not document:
            return None
        
        metadata_records = db.query(DocumentMetadata).filter(
            DocumentMetadata.document_id == document_id
        ).all()
        
        metadata_list = [
            MetadataKeyValue(
                key=record.key,
                value=record.value,
                value_type=record.value_type,
                source=record.source,
                confidence=record.confidence
            )
            for record in metadata_records
        ]
        
        return DocumentMetadataResponse(
            document_id=document.id,
            metadata=metadata_list
        )


# Global instance
document_service = DocumentService()
