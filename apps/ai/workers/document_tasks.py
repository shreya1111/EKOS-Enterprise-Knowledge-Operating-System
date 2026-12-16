"""Celery tasks for document processing."""
from celery import Task, chain
import numpy as np
from sqlalchemy.orm import Session
from datetime import datetime
import os
import traceback
from typing import Optional
import uuid

from workers.celery_app import celery_app
from models.database import get_db
from models import Document, DocumentChunk, ProcessingJob, ProcessingStatus
from ingestion.parsers.parser_factory import parser_factory
from ingestion.ocr.ocr_service import ocr_service
from ingestion.metadata.metadata_extractor import metadata_extractor
from ingestion.preprocessing.text_cleaner import text_cleaner
from ingestion.chunking import semantic_chunker, chunk_validator
from ingestion.embeddings import embedding_service, batch_processor
from ingestion.vectordb import vector_crud
from utils import logger, get_mime_type, settings


class DocumentProcessingTask(Task):
    """Base task with error handling and status updates."""
    
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Handle task failure."""
        document_id = args[0] if args else None
        
        if document_id:
            db = next(get_db())
            try:
                document = db.query(Document).filter(Document.id == document_id).first()
                if document:
                    document.processing_status = ProcessingStatus.FAILED
                    document.processing_error = str(exc)
                    document.processing_completed_at = datetime.utcnow()
                    db.commit()
                
                # Update job
                job = db.query(ProcessingJob).filter(
                    ProcessingJob.celery_task_id == task_id
                ).first()
                if job:
                    job.status = ProcessingStatus.FAILED
                    job.error_message = str(exc)
                    job.completed_at = datetime.utcnow()
                    db.commit()
                    
            finally:
                db.close()
        
        logger.error("Document processing task failed",
                    task_id=task_id,
                    document_id=document_id,
                    error=str(exc),
                    traceback=str(einfo))


@celery_app.task(base=DocumentProcessingTask, bind=True, name='process_document')
def process_document_task(self, document_id: str):
    """
    Main document processing task.
    
    Pipeline:
    1. Validate document exists
    2. Parse document (extract text, structure, metadata)
    3. Run OCR if needed
    4. Extract metadata
    5. Clean and normalize text
    6. Update document record
    7. Chain to chunking, embedding, and indexing
    """
    logger.info("Starting document processing", document_id=document_id, task_id=self.request.id)
    
    db = next(get_db())
    
    try:
        # Get document
        document = db.query(Document).filter(Document.id == document_id).first()
        
        if not document:
            raise ValueError(f"Document not found: {document_id}")
        
        # Update job with task ID
        job = db.query(ProcessingJob).filter(
            ProcessingJob.document_id == document_id,
            ProcessingJob.status == ProcessingStatus.PENDING
        ).order_by(ProcessingJob.created_at.desc()).first()
        
        if job:
            job.celery_task_id = self.request.id
            job.started_at = datetime.utcnow()
            job.status = ProcessingStatus.PROCESSING
            db.commit()
        
        # Update document status
        document.processing_status = ProcessingStatus.PROCESSING
        document.processing_started_at = datetime.utcnow()
        db.commit()
        
        # Step 1: Parse document
        logger.info("Parsing document", document_id=document_id)
        _update_progress(db, job, 10, "Parsing document...")

        file_path = document.file_path
        if not os.path.isabs(file_path):
            from storage import storage_service
            resolved = storage_service.get_full_path(file_path)
            if resolved:
                file_path = resolved
        
        parsed_doc = parser_factory.parse_document(
            file_path,
            document.mime_type
        )
        
        # Step 2: Run OCR if needed
        if parsed_doc.requires_ocr and document.ocr_required:
            logger.info("Running OCR", document_id=document_id)
            document.processing_status = ProcessingStatus.OCR_PROCESSING
            db.commit()
            _update_progress(db, job, 20, "Running OCR...")
            
            parsed_doc = _run_ocr(parsed_doc, document.file_path)
            
            document.ocr_completed = True
            document.ocr_confidence = int(parsed_doc.ocr_confidence * 100) if parsed_doc.ocr_confidence else None
            db.commit()
        
        # Step 3: Extract metadata
        logger.info("Extracting metadata", document_id=document_id)
        document.processing_status = ProcessingStatus.PARSING
        db.commit()
        _update_progress(db, job, 30, "Extracting metadata...")
        
        metadata_records = metadata_extractor.extract_metadata(
            parsed_doc,
            document_id,
            file_info={
                'filename': document.original_filename,
                'mime_type': document.mime_type,
                'file_size': document.file_size
            }
        )
        
        # Save metadata to database
        for record in metadata_records:
            db.add(record)
        db.commit()
        
        # Step 4: Clean and normalize text
        logger.info("Cleaning text", document_id=document_id)
        _update_progress(db, job, 40, "Cleaning and normalizing text...")
        
        clean_text = text_cleaner.clean_text(
            parsed_doc.text,
            remove_headers=True,
            remove_footers=True,
            normalize_whitespace=True,
            normalize_unicode=True,
            fix_broken_words=True,
            remove_page_numbers=True
        )
        
        # Step 5: Update document with extracted data
        logger.info("Updating document record", document_id=document_id)
        _update_progress(db, job, 45, "Parsing completed...")
        
        # Update document fields
        document.title = parsed_doc.metadata.title or document.title
        document.author = parsed_doc.metadata.author or document.author
        document.language = parsed_doc.metadata.language or document.language
        document.page_count = len(parsed_doc.pages)
        document.word_count = len(clean_text.split()) if clean_text else 0
        document.character_count = len(clean_text) if clean_text else 0
        
        # Extract keywords if available
        if parsed_doc.metadata.keywords:
            document.keywords = parsed_doc.metadata.keywords
        
        db.commit()
        
        logger.info("Document parsing completed",
                   document_id=document_id,
                   pages=len(parsed_doc.pages),
                   word_count=document.word_count)
        
        # Chain to next tasks: chunking -> embedding -> indexing
        result = chain(
            chunk_document_task.s({'clean_text': clean_text}, document_id),
            generate_embeddings_task.s(document_id),
            index_embeddings_task.s(document_id)
        ).apply_async()
        
        return {
            'document_id': document_id,
            'status': 'parsing_completed',
            'pages': len(parsed_doc.pages),
            'word_count': document.word_count,
            'chain_id': result.id
        }
        
    except Exception as e:
        logger.error("Document processing failed",
                    document_id=document_id,
                    error=str(e),
                    traceback=traceback.format_exc())
        
        # Update document
        document = db.query(Document).filter(Document.id == document_id).first()
        if document:
            document.processing_status = ProcessingStatus.FAILED
            document.processing_error = str(e)
            document.processing_completed_at = datetime.utcnow()
            document.processing_attempts += 1
            db.commit()
        
        # Update job
        if job:
            job.status = ProcessingStatus.FAILED
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            db.commit()
        
        raise
        
    finally:
        db.close()


def _update_progress(db: Session, job: Optional[ProcessingJob], percent: int, message: str):
    """Update job progress."""
    if job:
        job.progress_percent = percent
        job.progress_message = message
        db.commit()


def _run_ocr(parsed_doc, file_path: str):
    """Run OCR on document."""
    mime_type = get_mime_type(file_path)
    
    # Handle PDFs
    if mime_type == 'application/pdf':
        ocr_results = ocr_service.process_pdf(file_path)
        
        # Update pages with OCR text
        for i, (page, ocr_result) in enumerate(zip(parsed_doc.pages, ocr_results)):
            if ocr_result.text:
                # Append or replace text
                if page.text.strip():
                    page.text += '\n\n' + ocr_result.text
                else:
                    page.text = ocr_result.text
        
        # Update full text
        parsed_doc.text = '\n\n'.join(page.text for page in parsed_doc.pages)
        
        # Average confidence
        confidences = [r.confidence for r in ocr_results if r.confidence > 0]
        if confidences:
            parsed_doc.ocr_confidence = sum(confidences) / len(confidences)
    
    # Handle images
    elif mime_type.startswith('image/'):
        ocr_result = ocr_service.process_image(file_path)
        
        if ocr_result.text:
            parsed_doc.pages[0].text = ocr_result.text
            parsed_doc.text = ocr_result.text
            parsed_doc.ocr_confidence = ocr_result.confidence
    
    return parsed_doc


@celery_app.task(name='reprocess_document')
def reprocess_document_task(document_id: str):
    """Reprocess a document."""
    logger.info("Reprocessing document", document_id=document_id)
    return process_document_task(document_id)


@celery_app.task(name='batch_process_documents')
def batch_process_documents_task(document_ids: list):
    """Batch process multiple documents."""
    logger.info("Batch processing documents", count=len(document_ids))
    
    results = []
    for document_id in document_ids:
        try:
            result = process_document_task(document_id)
            results.append({'document_id': document_id, 'status': 'success', 'result': result})
        except Exception as e:
            results.append({'document_id': document_id, 'status': 'failed', 'error': str(e)})
    
    return results


@celery_app.task(base=DocumentProcessingTask, bind=True, name='chunk_document')
def chunk_document_task(self, previous_result, document_id: str):
    """
    Chunk document into semantic units.
    
    Args:
        previous_result: Result from previous task
        document_id: Document ID
    """
    logger.info("Starting document chunking", document_id=document_id, task_id=self.request.id)
    
    db = next(get_db())
    
    try:
        # Get document
        document = db.query(Document).filter(Document.id == document_id).first()
        
        if not document:
            raise ValueError(f"Document not found: {document_id}")
        
        # Update status
        document.processing_status = ProcessingStatus.CHUNKING
        db.commit()
        
        # Get clean text from previous result
        clean_text = previous_result.get('clean_text', '')
        
        if not clean_text:
            # Fallback: reconstruct from parsed document
            file_path = document.file_path
            if not os.path.isabs(file_path):
                from storage import storage_service
                resolved = storage_service.get_full_path(file_path)
                if resolved:
                    file_path = resolved
            parsed_doc = parser_factory.parse_document(
                file_path,
                document.mime_type
            )
            clean_text = text_cleaner.clean_text(parsed_doc.text)
        
        # Chunk document
        logger.info("Chunking document text", document_id=document_id, text_length=len(clean_text))
        
        chunks = semantic_chunker.chunk_document(
            text=clean_text,
            document_id=document_id,
            metadata={
                'language': document.language,
                'document_type': document.document_type.value if document.document_type else None
            }
        )
        
        # Validate chunks
        validation_result = chunk_validator.validate_chunks(chunks)
        
        if not validation_result['is_valid']:
            logger.warning("Chunk validation failed",
                          document_id=document_id,
                          errors=validation_result['errors'])
        
        # Save chunks to database
        chunk_records = []
        for chunk in chunks:
            chunk_record = DocumentChunk(
                id=str(uuid.uuid4()),
                document_id=document_id,
                chunk_text=chunk.text,
                chunk_index=chunk.metadata.chunk_index,
                chunk_hash=chunk.metadata.chunk_hash,
                page_number=chunk.metadata.page_number,
                section=chunk.metadata.section,
                heading=chunk.metadata.heading,
                parent_heading=chunk.metadata.parent_heading,
                token_count=chunk.metadata.token_count,
                character_count=chunk.metadata.character_count,
                language=chunk.metadata.language,
                embedded=False
            )
            chunk_records.append(chunk_record)
            db.add(chunk_record)
        
        # Link chunks (previous/next)
        for i in range(len(chunk_records)):
            if i > 0:
                chunk_records[i].previous_chunk_id = chunk_records[i - 1].id
            if i < len(chunk_records) - 1:
                chunk_records[i].next_chunk_id = chunk_records[i + 1].id
        
        # Update document
        document.total_chunks = len(chunk_records)
        document.embedded_chunks = 0
        
        db.commit()
        
        logger.info("Document chunked successfully",
                   document_id=document_id,
                   total_chunks=len(chunk_records),
                   validation=validation_result)
        
        return {
            'document_id': document_id,
            'status': 'chunked',
            'total_chunks': len(chunk_records),
            'validation': validation_result
        }
    
    except Exception as e:
        logger.error("Document chunking failed",
                    document_id=document_id,
                    error=str(e),
                    traceback=traceback.format_exc())
        
        # Update document
        document = db.query(Document).filter(Document.id == document_id).first()
        if document:
            document.processing_status = ProcessingStatus.FAILED
            document.processing_error = f"Chunking failed: {str(e)}"
            db.commit()
        
        raise
    
    finally:
        db.close()


@celery_app.task(base=DocumentProcessingTask, bind=True, name='generate_embeddings')
def generate_embeddings_task(self, previous_result, document_id: str):
    """
    Generate embeddings for document chunks.
    
    Args:
        previous_result: Result from previous task
        document_id: Document ID
    """
    logger.info("Starting embedding generation", document_id=document_id, task_id=self.request.id)
    
    db = next(get_db())
    
    try:
        # Get document
        document = db.query(Document).filter(Document.id == document_id).first()
        
        if not document:
            raise ValueError(f"Document not found: {document_id}")
        
        # Update status
        document.processing_status = ProcessingStatus.EMBEDDING
        db.commit()
        
        # Get chunks
        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).order_by(DocumentChunk.chunk_index).all()
        
        if not chunks:
            raise ValueError(f"No chunks found for document: {document_id}")
        
        # Extract chunk texts
        chunk_texts = [chunk.chunk_text for chunk in chunks]
        
        # Generate embeddings in batches
        logger.info("Generating embeddings",
                   document_id=document_id,
                   chunk_count=len(chunks))
        
        def progress_callback(current, total):
            progress_percent = int(50 + (current / total * 40))  # 50-90%
            logger.debug("Embedding progress",
                        document_id=document_id,
                        current=current,
                        total=total,
                        percent=progress_percent)
        
        result = batch_processor.process_with_retry(
            texts=chunk_texts,
            use_cache=True,
            normalize=True,
            progress_callback=progress_callback
        )
        
        if result.failed > 0:
            logger.warning("Some embeddings failed",
                          document_id=document_id,
                          failed=result.failed,
                          errors=result.errors)
        
        # Extract embeddings in order
        embeddings = [result.embeddings[i] for i in range(len(chunks)) if i in result.embeddings]
        successful_chunks = [chunks[i] for i in range(len(chunks)) if i in result.embeddings]
        
        # Update document metadata
        document.embedding_model = settings.embedding_model
        document.embedding_dimension = embedding_service.get_dimension()
        document.embedded_chunks = len(embeddings)
        
        db.commit()
        
        logger.info("Embeddings generated successfully",
                   document_id=document_id,
                   successful=result.successful,
                   failed=result.failed)
        
        return {
            'document_id': document_id,
            'status': 'embeddings_generated',
            'successful': result.successful,
            'failed': result.failed,
            'chunk_ids': [chunk.id for chunk in successful_chunks],
            'embeddings': [vector.tolist() for vector in embeddings]
        }
    
    except Exception as e:
        logger.error("Embedding generation failed",
                    document_id=document_id,
                    error=str(e),
                    traceback=traceback.format_exc())
        
        # Update document
        document = db.query(Document).filter(Document.id == document_id).first()
        if document:
            document.processing_status = ProcessingStatus.FAILED
            document.processing_error = f"Embedding failed: {str(e)}"
            db.commit()
        
        raise
    
    finally:
        db.close()


@celery_app.task(base=DocumentProcessingTask, bind=True, name='index_embeddings')
def index_embeddings_task(self, previous_result, document_id: str):
    """
    Index embeddings in ChromaDB.
    
    Args:
        previous_result: Result from previous task
        document_id: Document ID
    """
    logger.info("Starting embedding indexing", document_id=document_id, task_id=self.request.id)
    
    db = next(get_db())
    
    try:
        # Get document
        document = db.query(Document).filter(Document.id == document_id).first()
        
        if not document:
            raise ValueError(f"Document not found: {document_id}")
        
        # Update status
        document.processing_status = ProcessingStatus.INDEXING
        db.commit()
        
        # Get chunks and embeddings from previous result
        # Celery uses JSON. Reload tenant-bound rows in this worker's session.
        ids = previous_result.get('chunk_ids', [])
        rows = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id, DocumentChunk.id.in_(ids)
        ).all()
        by_id = {row.id: row for row in rows}
        if len(by_id) != len(ids):
            raise ValueError('Chunk set changed before indexing')
        chunks = [by_id[key] for key in ids]
        embeddings = [np.asarray(v, dtype=np.float32) for v in previous_result.get('embeddings', [])]
        
        if not chunks or not embeddings:
            raise ValueError("No chunks or embeddings in previous result")
        
        # Add to vector database
        logger.info("Indexing embeddings in ChromaDB",
                   document_id=document_id,
                   count=len(embeddings))
        
        embedding_records = vector_crud.add_chunk_embeddings(
            db=db,
            document_id=document_id,
            organization_id=document.organization_id,
            chunks=chunks,
            embeddings=embeddings,
            model=document.embedding_model,
            dimension=document.embedding_dimension,
            document=document
        )
        
        # Mark as completed
        document.processing_status = ProcessingStatus.COMPLETED
        document.processing_completed_at = datetime.utcnow()
        document.processing_error = None
        
        db.commit()
        
        # Update job
        job = db.query(ProcessingJob).filter(
            ProcessingJob.document_id == document_id
        ).order_by(ProcessingJob.created_at.desc()).first()
        
        if job:
            job.status = ProcessingStatus.COMPLETED
            job.progress_percent = 100
            job.progress_message = "Processing completed successfully"
            job.completed_at = datetime.utcnow()
            job.result = {
                'total_chunks': document.total_chunks,
                'embedded_chunks': document.embedded_chunks,
                'embeddings_indexed': len(embedding_records),
                'model': document.embedding_model,
                'dimension': document.embedding_dimension
            }
            db.commit()
        
        logger.info("Document processing pipeline completed",
                   document_id=document_id,
                   total_chunks=document.total_chunks,
                   embedded=document.embedded_chunks)
        
        return {
            'document_id': document_id,
            'status': 'completed',
            'total_chunks': document.total_chunks,
            'embedded_chunks': document.embedded_chunks,
            'embeddings_indexed': len(embedding_records)
        }
    
    except Exception as e:
        logger.error("Embedding indexing failed",
                    document_id=document_id,
                    error=str(e),
                    traceback=traceback.format_exc())
        
        # Update document
        document = db.query(Document).filter(Document.id == document_id).first()
        if document:
            document.processing_status = ProcessingStatus.FAILED
            document.processing_error = f"Indexing failed: {str(e)}"
            document.processing_completed_at = datetime.utcnow()
            db.commit()
        
        # Update job
        job = db.query(ProcessingJob).filter(
            ProcessingJob.document_id == document_id
        ).order_by(ProcessingJob.created_at.desc()).first()
        
        if job:
            job.status = ProcessingStatus.FAILED
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            db.commit()
        
        raise
    
    finally:
        db.close()
