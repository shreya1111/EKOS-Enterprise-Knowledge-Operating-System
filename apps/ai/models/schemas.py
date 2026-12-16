"""Pydantic schemas for API validation."""
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class DocumentTypeEnum(str, Enum):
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


class ProcessingStatusEnum(str, Enum):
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


class SecurityClassificationEnum(str, Enum):
    """Security classification."""
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class DocumentUploadResponse(BaseModel):
    """Response for document upload."""
    document_id: str
    filename: str
    file_size: int
    status: ProcessingStatusEnum
    message: str
    
    class Config:
        from_attributes = True


class DocumentMetadataSchema(BaseModel):
    """Document metadata schema."""
    title: Optional[str] = None
    author: Optional[str] = None
    department: Optional[str] = None
    language: str = "en"
    keywords: Optional[List[str]] = None
    topics: Optional[List[str]] = None
    security_classification: SecurityClassificationEnum = SecurityClassificationEnum.INTERNAL


class DocumentResponse(BaseModel):
    """Document response schema."""
    id: str
    organization_id: str
    uploaded_by: str
    filename: str
    original_filename: str
    file_size: int
    mime_type: str
    document_type: DocumentTypeEnum
    
    title: Optional[str] = None
    author: Optional[str] = None
    department: Optional[str] = None
    language: str
    keywords: Optional[List[str]] = None
    topics: Optional[List[str]] = None
    security_classification: SecurityClassificationEnum
    
    page_count: Optional[int] = None
    word_count: Optional[int] = None
    character_count: Optional[int] = None
    
    processing_status: ProcessingStatusEnum
    processing_error: Optional[str] = None
    
    ocr_required: bool
    ocr_completed: bool
    ocr_confidence: Optional[int] = None
    
    total_chunks: int
    embedded_chunks: int
    
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    """Paginated document list response."""
    documents: List[DocumentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ProcessingStatusResponse(BaseModel):
    """Processing status response."""
    document_id: str
    status: ProcessingStatusEnum
    progress_percent: int
    progress_message: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class ChunkResponse(BaseModel):
    """Document chunk response."""
    id: str
    document_id: str
    chunk_text: str
    chunk_index: int
    page_number: Optional[int] = None
    section: Optional[str] = None
    heading: Optional[str] = None
    parent_heading: Optional[str] = None
    token_count: Optional[int] = None
    character_count: Optional[int] = None
    embedded: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class ChunkListResponse(BaseModel):
    """Paginated chunk list response."""
    chunks: List[ChunkResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class MetadataKeyValue(BaseModel):
    """Metadata key-value pair."""
    key: str
    value: Any
    value_type: str
    source: str
    confidence: Optional[int] = None


class DocumentMetadataResponse(BaseModel):
    """Document metadata response."""
    document_id: str
    metadata: List[MetadataKeyValue]
    
    class Config:
        from_attributes = True


class ErrorResponse(BaseModel):
    """Error response."""
    success: bool = False
    message: str
    error_code: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class SuccessResponse(BaseModel):
    """Success response."""
    success: bool = True
    message: str
    data: Optional[Dict[str, Any]] = None
