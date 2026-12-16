"""Semantic chunking engine for enterprise documents."""
from typing import List, Dict, Optional
from dataclasses import dataclass
import hashlib
import re
from langchain_text_splitters import RecursiveCharacterTextSplitter
from ingestion.chunking.token_counter import token_counter
from utils import logger


@dataclass
class ChunkMetadata:
    """Metadata for a document chunk."""
    document_id: str
    chunk_index: int
    chunk_hash: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    heading: Optional[str] = None
    parent_heading: Optional[str] = None
    token_count: int = 0
    character_count: int = 0
    language: str = "en"


@dataclass
class DocumentChunk:
    """Document chunk with content and metadata."""
    text: str
    metadata: ChunkMetadata


class SemanticChunker:
    """
    Enterprise semantic chunking engine.
    
    Intelligently splits documents while preserving:
    - Tables
    - Lists
    - Headings
    - Code blocks
    - Captions
    - Section hierarchy
    """
    
    def __init__(
        self,
        chunk_size: int = 800,
        chunk_overlap: int = 120,
        min_chunk_size: int = 200,
        max_chunk_size: int = 1000
    ):
        """
        Initialize semantic chunker.
        
        Args:
            chunk_size: Target tokens per chunk (default 800)
            chunk_overlap: Overlap tokens between chunks (default 120)
            min_chunk_size: Minimum tokens per chunk (default 200)
            max_chunk_size: Maximum tokens per chunk (default 1000)
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.max_chunk_size = max_chunk_size
        
        # Configure text splitter with semantic separators
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size * 4,  # Approximate character count (4 chars per token)
            chunk_overlap=chunk_overlap * 4,
            length_function=lambda x: token_counter.count_tokens(x),
            separators=[
                "\n\n\n",  # Multiple blank lines (section breaks)
                "\n\n",    # Double newline (paragraph breaks)
                "\n",      # Single newline
                ". ",      # Sentence breaks
                ", ",      # Clause breaks
                " ",       # Word breaks
                ""         # Character breaks (last resort)
            ],
            keep_separator=True,
            is_separator_regex=False
        )
        
        logger.info("Semantic chunker initialized",
                   chunk_size=chunk_size,
                   overlap=chunk_overlap,
                   min_size=min_chunk_size,
                   max_size=max_chunk_size)
    
    def chunk_document(
        self,
        text: str,
        document_id: str,
        metadata: Optional[Dict] = None
    ) -> List[DocumentChunk]:
        """
        Chunk document into semantic units.
        
        Args:
            text: Full document text
            document_id: Document ID
            metadata: Optional metadata (page numbers, sections, etc.)
            
        Returns:
            List of document chunks with metadata
        """
        if not text or not text.strip():
            logger.warning("Empty document provided for chunking", document_id=document_id)
            return []
        
        metadata = metadata or {}
        
        # Preprocess text
        processed_text = self._preprocess_text(text)
        
        # Detect and preserve special structures
        protected_ranges = self._detect_protected_structures(processed_text)
        
        # Split into chunks
        raw_chunks = self._split_with_protection(processed_text, protected_ranges)
        
        # Post-process chunks
        chunks = []
        for idx, chunk_text in enumerate(raw_chunks):
            # Skip empty or too small chunks
            token_count = token_counter.count_tokens(chunk_text)
            
            if token_count < self.min_chunk_size:
                # Merge with previous chunk if possible
                if chunks and token_counter.count_tokens(chunks[-1].text + " " + chunk_text) <= self.max_chunk_size:
                    chunks[-1].text += " " + chunk_text
                    chunks[-1].metadata.token_count = token_counter.count_tokens(chunks[-1].text)
                    chunks[-1].metadata.character_count = len(chunks[-1].text)
                    continue
                elif token_count < 50:  # Skip very small chunks
                    continue
            
            # Create chunk metadata
            chunk_hash = hashlib.sha256(chunk_text.encode()).hexdigest()
            
            chunk_metadata = ChunkMetadata(
                document_id=document_id,
                chunk_index=idx,
                chunk_hash=chunk_hash,
                page_number=metadata.get('page_number'),
                section=metadata.get('section'),
                heading=self._extract_heading(chunk_text),
                parent_heading=metadata.get('parent_heading'),
                token_count=token_count,
                character_count=len(chunk_text),
                language=metadata.get('language', 'en')
            )
            
            chunk = DocumentChunk(
                text=chunk_text.strip(),
                metadata=chunk_metadata
            )
            
            chunks.append(chunk)
        
        # Update chunk indices
        for idx, chunk in enumerate(chunks):
            chunk.metadata.chunk_index = idx
        
        logger.info("Document chunked successfully",
                   document_id=document_id,
                   total_chunks=len(chunks),
                   avg_tokens=sum(c.metadata.token_count for c in chunks) / len(chunks) if chunks else 0)
        
        return chunks
    
    def _preprocess_text(self, text: str) -> str:
        """Preprocess text before chunking."""
        # Normalize whitespace
        text = re.sub(r'\r\n', '\n', text)
        text = re.sub(r'\r', '\n', text)
        
        # Remove excessive blank lines (more than 3)
        text = re.sub(r'\n{4,}', '\n\n\n', text)
        
        # Normalize spaces
        text = re.sub(r'[ \t]+', ' ', text)
        
        return text
    
    def _detect_protected_structures(self, text: str) -> List[tuple]:
        """
        Detect structures that should not be split.
        
        Returns:
            List of (start, end) positions for protected ranges
        """
        protected = []
        
        # Detect tables (simplified - lines with multiple tabs or pipes)
        table_pattern = r'(?:(?:[^\n]*\|[^\n]*\n){2,})|(?:(?:[^\n]*\t[^\n]*\n){2,})'
        for match in re.finditer(table_pattern, text):
            protected.append((match.start(), match.end()))
        
        # Detect code blocks
        code_pattern = r'```[\s\S]*?```|`[^`]+`'
        for match in re.finditer(code_pattern, text):
            protected.append((match.start(), match.end()))
        
        # Detect lists (multiple consecutive lines starting with bullets or numbers)
        list_pattern = r'(?:(?:^|\n)(?:[-*•]|\d+\.)\s+[^\n]+\n){2,}'
        for match in re.finditer(list_pattern, text, re.MULTILINE):
            protected.append((match.start(), match.end()))
        
        # Sort and merge overlapping ranges
        if protected:
            protected.sort()
            merged = [protected[0]]
            for start, end in protected[1:]:
                if start <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], end))
                else:
                    merged.append((start, end))
            return merged
        
        return []
    
    def _split_with_protection(self, text: str, protected_ranges: List[tuple]) -> List[str]:
        """Split text while protecting special structures."""
        if not protected_ranges:
            return self.splitter.split_text(text)
        
        chunks = []
        last_end = 0
        
        for start, end in protected_ranges:
            # Split text before protected range
            if start > last_end:
                before_text = text[last_end:start]
                if before_text.strip():
                    chunks.extend(self.splitter.split_text(before_text))
            
            # Add protected range as single chunk (if not too large)
            protected_text = text[start:end]
            protected_tokens = token_counter.count_tokens(protected_text)
            
            if protected_tokens <= self.max_chunk_size:
                chunks.append(protected_text)
            else:
                # If protected structure is too large, split it anyway
                chunks.extend(self.splitter.split_text(protected_text))
            
            last_end = end
        
        # Split remaining text
        if last_end < len(text):
            remaining_text = text[last_end:]
            if remaining_text.strip():
                chunks.extend(self.splitter.split_text(remaining_text))
        
        return chunks
    
    def _extract_heading(self, text: str) -> Optional[str]:
        """Extract heading from chunk if present."""
        lines = text.strip().split('\n')
        
        if not lines:
            return None
        
        first_line = lines[0].strip()
        
        # Check for markdown heading
        if first_line.startswith('#'):
            return first_line.lstrip('#').strip()
        
        # Check for underlined heading (next line is all = or -)
        if len(lines) > 1 and re.match(r'^[=-]{3,}$', lines[1].strip()):
            return first_line
        
        # Check if first line looks like a heading (short, title case, no period)
        if len(first_line) < 100 and not first_line.endswith('.') and first_line[0].isupper():
            return first_line
        
        return None


# Global instance
semantic_chunker = SemanticChunker()
