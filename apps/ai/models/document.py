"""Document models for database."""
from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Enum as SQLEnum, BigInteger
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
import enum
from .database import Base


class DocumentType(str, enum.Enum):
    """Document types."""
    PDF = "pdf"
    DOCX = "docx"
    DOC = "doc"
    TXT = "txt"
    MARKDOWN = "markdown"
    CSV = "csv"
    XLSX = "xlsx"
    XLS = "xls"
    PPTX = "pptx"
    PPT = "ppt"
    IMAGE = "image"
    OTHER = "other"


class ProcessingStatus(str, enum.Enum):
    """Processing status."""
    PENDING = "pending"
    UPLOADING = "uploading"
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    OCR_PROCESSING = "ocr_processing"
    PARSING = "parsing"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SecurityClassification(str, enum.Enum):
    """Security classification levels."""
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class Document(Base):
    """Main document table."""
    __tablename__ = "ai_documents"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), nullable=False, index=True)
    uploaded_by = Column(String(36), nullable=False)
    
    # File information
    filename = Column(String(512), nullable=False)
    original_filename = Column(String(512), nullable=False)
    file_path = Column(String(1024), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    mime_type = Column(String(128), nullable=False)
    file_hash = Column(String(64), nullable=False, index=True)
    document_type = Column(SQLEnum(DocumentType), nullable=False)
    
    # Metadata
    title = Column(String(512))
    author = Column(String(256))
    department = Column(String(256))
    language = Column(String(10), default="en")
    keywords = Column(JSON)
    topics = Column(JSON)
    security_classification = Column(SQLEnum(SecurityClassification), default=SecurityClassification.INTERNAL)
    
    # Document properties
    page_count = Column(Integer)
    word_count = Column(Integer)
    character_count = Column(Integer)
    
    # Processing
    processing_status = Column(SQLEnum(ProcessingStatus), default=ProcessingStatus.PENDING, index=True)
    processing_started_at = Column(DateTime(timezone=True))
    processing_completed_at = Column(DateTime(timezone=True))
    processing_error = Column(Text)
    processing_attempts = Column(Integer, default=0)
    
    # OCR
    ocr_required = Column(Boolean, default=False)
    ocr_completed = Column(Boolean, default=False)
    ocr_confidence = Column(Integer)
    
    # Embeddings
    embedding_model = Column(String(128))
    embedding_dimension = Column(Integer)
    total_chunks = Column(Integer, default=0)
    embedded_chunks = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True))
    
    # Relationships
    versions = relationship("DocumentVersion", back_populates="document", cascade="all, delete-orphan")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    processing_jobs = relationship("ProcessingJob", back_populates="document", cascade="all, delete-orphan")
    metadata_records = relationship("DocumentMetadata", back_populates="document", cascade="all, delete-orphan")


class DocumentVersion(Base):
    """Document version history."""
    __tablename__ = "ai_document_versions"

    id = Column(String(36), primary_key=True)
    document_id = Column(String(36), ForeignKey("ai_documents.id", ondelete="CASCADE"), nullable=False)
    version_number = Column(Integer, nullable=False)
    
    file_path = Column(String(1024), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    file_hash = Column(String(64), nullable=False)
    
    changes = Column(Text)
    created_by = Column(String(36), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    document = relationship("Document", back_populates="versions")


class DocumentChunk(Base):
    """Document chunks for vector storage."""
    __tablename__ = "ai_document_chunks"

    id = Column(String(36), primary_key=True)
    document_id = Column(String(36), ForeignKey("ai_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Chunk content
    chunk_text = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    chunk_hash = Column(String(64), nullable=False)
    
    # Position in document
    page_number = Column(Integer)
    section = Column(String(256))
    heading = Column(String(512))
    parent_heading = Column(String(512))
    
    # Chunk metadata
    token_count = Column(Integer)
    character_count = Column(Integer)
    language = Column(String(10))
    
    # Embedding
    embedding_id = Column(String(36), index=True)
    embedded = Column(Boolean, default=False)
    embedding_model = Column(String(128))
    
    # Context
    previous_chunk_id = Column(String(36))
    next_chunk_id = Column(String(36))
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    document = relationship("Document", back_populates="chunks")


class Embedding(Base):
    """Embedding records."""
    __tablename__ = "ai_embeddings"

    id = Column(String(36), primary_key=True)
    chunk_id = Column(String(36), ForeignKey("ai_document_chunks.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("ai_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), nullable=False, index=True)
    
    # Embedding details
    model = Column(String(128), nullable=False)
    dimension = Column(Integer, nullable=False)
    vector_id = Column(String(128), nullable=False, index=True)  # ChromaDB ID
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ProcessingJob(Base):
    """Background processing jobs."""
    __tablename__ = "ai_processing_jobs"

    id = Column(String(36), primary_key=True)
    document_id = Column(String(36), ForeignKey("ai_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), nullable=False, index=True)
    
    # Job details
    job_type = Column(String(64), nullable=False)
    status = Column(SQLEnum(ProcessingStatus), default=ProcessingStatus.PENDING, index=True)
    celery_task_id = Column(String(128), index=True)
    
    # Progress
    progress_percent = Column(Integer, default=0)
    progress_message = Column(Text)
    
    # Results
    result = Column(JSON)
    error_message = Column(Text)
    
    # Timing
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    document = relationship("Document", back_populates="processing_jobs")


class DocumentMetadata(Base):
    """Extended document metadata."""
    __tablename__ = "ai_document_metadata"

    id = Column(String(36), primary_key=True)
    document_id = Column(String(36), ForeignKey("ai_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Extracted metadata
    key = Column(String(128), nullable=False)
    value = Column(Text)
    value_type = Column(String(32))  # string, number, date, array, object
    source = Column(String(64))  # ocr, parser, user, system
    confidence = Column(Integer)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    document = relationship("Document", back_populates="metadata_records")


class AuditLog(Base):
    """Audit log for document operations."""
    __tablename__ = "ai_audit_logs"

    id = Column(String(36), primary_key=True)
    document_id = Column(String(36), index=True)
    organization_id = Column(String(36), nullable=False, index=True)
    user_id = Column(String(36), nullable=False)
    
    action = Column(String(64), nullable=False)
    resource = Column(String(64), nullable=False)
    resource_id = Column(String(36))
    
    details = Column(JSON)
    ip_address = Column(String(45))
    user_agent = Column(Text)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
