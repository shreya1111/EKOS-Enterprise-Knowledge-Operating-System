"""Base parser interface for all document parsers."""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum


class ContentType(str, Enum):
    """Content type enumeration."""
    TEXT = "text"
    TABLE = "table"
    IMAGE = "image"
    LIST = "list"
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    CAPTION = "caption"
    LINK = "link"


@dataclass
class DocumentLink:
    """Document link."""
    text: str
    url: str
    page: Optional[int] = None


@dataclass
class DocumentImage:
    """Document image."""
    page: int
    bbox: Optional[tuple] = None
    caption: Optional[str] = None
    image_data: Optional[bytes] = None
    format: Optional[str] = None


@dataclass
class DocumentTable:
    """Document table."""
    page: int
    rows: List[List[str]]
    headers: Optional[List[str]] = None
    bbox: Optional[tuple] = None


@dataclass
class DocumentList:
    """Document list."""
    items: List[str]
    ordered: bool = False
    page: Optional[int] = None


@dataclass
class DocumentSection:
    """Document section."""
    title: str
    content: str
    level: int = 1
    page: Optional[int] = None
    subsections: List['DocumentSection'] = field(default_factory=list)


@dataclass
class DocumentPage:
    """Document page."""
    page_number: int
    text: str
    width: Optional[float] = None
    height: Optional[float] = None
    rotation: Optional[int] = None
    images: List[DocumentImage] = field(default_factory=list)
    tables: List[DocumentTable] = field(default_factory=list)


@dataclass
class DocumentMetadata:
    """Document metadata."""
    title: Optional[str] = None
    author: Optional[str] = None
    subject: Optional[str] = None
    keywords: Optional[List[str]] = None
    creator: Optional[str] = None
    producer: Optional[str] = None
    creation_date: Optional[str] = None
    modification_date: Optional[str] = None
    language: Optional[str] = None
    page_count: Optional[int] = None


@dataclass
class ParsedDocument:
    """Common document model returned by all parsers."""
    # Core content
    pages: List[DocumentPage]
    text: str  # Full document text
    
    # Structure
    sections: List[DocumentSection]
    paragraphs: List[str]
    headings: List[str]
    
    # Tables and images
    tables: List[DocumentTable]
    images: List[DocumentImage]
    lists: List[DocumentList]
    
    # Links
    links: List[DocumentLink]
    
    # Metadata
    metadata: DocumentMetadata
    
    # Processing info
    requires_ocr: bool = False
    ocr_confidence: Optional[float] = None
    parser_name: str = ""
    processing_time: Optional[float] = None


class BaseParser(ABC):
    """Base class for all document parsers."""
    
    def __init__(self):
        self.parser_name = self.__class__.__name__
    
    @abstractmethod
    def can_parse(self, file_path: str, mime_type: str) -> bool:
        """Check if this parser can handle the file."""
        pass
    
    @abstractmethod
    def parse(self, file_path: str) -> ParsedDocument:
        """Parse document and return structured content."""
        pass
    
    def extract_metadata(self, file_path: str) -> DocumentMetadata:
        """Extract document metadata. Override if needed."""
        return DocumentMetadata()
    
    def _clean_text(self, text: str) -> str:
        """Basic text cleaning. Override for parser-specific cleaning."""
        if not text:
            return ""
        
        # Remove null bytes
        text = text.replace('\x00', '')
        
        # Normalize whitespace
        import re
        text = re.sub(r'\s+', ' ', text)
        
        return text.strip()
