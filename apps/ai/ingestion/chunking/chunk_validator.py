"""Chunk validation utilities."""
from typing import List, Dict, Optional
from dataclasses import dataclass
from ingestion.chunking.semantic_chunker import DocumentChunk
from ingestion.chunking.token_counter import token_counter
from utils import logger


@dataclass
class ValidationResult:
    """Chunk validation result."""
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]


class ChunkValidator:
    """Validates document chunks for quality and consistency."""
    
    def __init__(
        self,
        min_token_count: int = 200,
        max_token_count: int = 1000,
        min_char_count: int = 100,
        max_char_count: int = 5000
    ):
        """
        Initialize chunk validator.
        
        Args:
            min_token_count: Minimum tokens per chunk
            max_token_count: Maximum tokens per chunk
            min_char_count: Minimum characters per chunk
            max_char_count: Maximum characters per chunk
        """
        self.min_token_count = min_token_count
        self.max_token_count = max_token_count
        self.min_char_count = min_char_count
        self.max_char_count = max_char_count
        
        logger.info("Chunk validator initialized",
                   min_tokens=min_token_count,
                   max_tokens=max_token_count)
    
    def validate_chunk(self, chunk: DocumentChunk) -> ValidationResult:
        """
        Validate a single chunk.
        
        Args:
            chunk: Document chunk to validate
            
        Returns:
            ValidationResult with errors, warnings, and suggestions
        """
        errors = []
        warnings = []
        suggestions = []
        
        # Validate text content
        if not chunk.text or not chunk.text.strip():
            errors.append("Chunk text is empty")
            return ValidationResult(False, errors, warnings, suggestions)
        
        # Validate token count
        if chunk.metadata.token_count < self.min_token_count:
            warnings.append(f"Chunk has only {chunk.metadata.token_count} tokens (minimum: {self.min_token_count})")
            suggestions.append("Consider merging with adjacent chunks")
        
        if chunk.metadata.token_count > self.max_token_count:
            errors.append(f"Chunk exceeds maximum token count: {chunk.metadata.token_count} > {self.max_token_count}")
            suggestions.append("Split chunk into smaller pieces")
        
        # Validate character count
        if chunk.metadata.character_count < self.min_char_count:
            warnings.append(f"Chunk has only {chunk.metadata.character_count} characters")
        
        if chunk.metadata.character_count > self.max_char_count:
            errors.append(f"Chunk exceeds maximum character count: {chunk.metadata.character_count} > {self.max_char_count}")
        
        # Validate metadata
        if not chunk.metadata.document_id:
            errors.append("Missing document_id in metadata")
        
        if chunk.metadata.chunk_index < 0:
            errors.append("Invalid chunk_index (must be >= 0)")
        
        if not chunk.metadata.chunk_hash:
            errors.append("Missing chunk_hash in metadata")
        
        # Content quality checks
        if len(chunk.text.strip().split()) < 10:
            warnings.append("Chunk contains very few words")
        
        # Check for excessive whitespace
        whitespace_ratio = (len(chunk.text) - len(chunk.text.strip())) / len(chunk.text) if len(chunk.text) > 0 else 0
        if whitespace_ratio > 0.3:
            warnings.append("Chunk contains excessive whitespace")
            suggestions.append("Clean up whitespace")
        
        # Check for repeated content
        words = chunk.text.lower().split()
        if len(words) > 0:
            unique_ratio = len(set(words)) / len(words)
            if unique_ratio < 0.3:
                warnings.append("Chunk may contain repetitive content")
        
        is_valid = len(errors) == 0
        
        if not is_valid:
            logger.warning("Chunk validation failed",
                          chunk_index=chunk.metadata.chunk_index,
                          errors=errors)
        
        return ValidationResult(is_valid, errors, warnings, suggestions)
    
    def validate_chunks(self, chunks: List[DocumentChunk]) -> Dict[str, any]:
        """
        Validate all chunks in a document.
        
        Args:
            chunks: List of document chunks
            
        Returns:
            Dictionary with validation summary
        """
        if not chunks:
            logger.warning("No chunks provided for validation")
            return {
                'total_chunks': 0,
                'valid_chunks': 0,
                'invalid_chunks': 0,
                'chunks_with_warnings': 0,
                'is_valid': False,
                'errors': ['No chunks provided'],
                'warnings': [],
                'suggestions': []
            }
        
        results = [self.validate_chunk(chunk) for chunk in chunks]
        
        valid_count = sum(1 for r in results if r.is_valid)
        invalid_count = len(results) - valid_count
        warnings_count = sum(1 for r in results if r.warnings)
        
        all_errors = []
        all_warnings = []
        all_suggestions = []
        
        for idx, result in enumerate(results):
            if result.errors:
                all_errors.extend([f"Chunk {idx}: {e}" for e in result.errors])
            if result.warnings:
                all_warnings.extend([f"Chunk {idx}: {w}" for w in result.warnings])
            if result.suggestions:
                all_suggestions.extend([f"Chunk {idx}: {s}" for s in result.suggestions])
        
        # Check for continuity (indices should be sequential)
        for i in range(len(chunks) - 1):
            if chunks[i + 1].metadata.chunk_index != chunks[i].metadata.chunk_index + 1:
                all_errors.append(f"Chunk indices not sequential: {chunks[i].metadata.chunk_index} -> {chunks[i + 1].metadata.chunk_index}")
        
        # Check for duplicate hashes
        hashes = [c.metadata.chunk_hash for c in chunks]
        if len(hashes) != len(set(hashes)):
            all_warnings.append("Duplicate chunk hashes detected")
        
        is_valid = invalid_count == 0 and len(all_errors) == 0
        
        summary = {
            'total_chunks': len(chunks),
            'valid_chunks': valid_count,
            'invalid_chunks': invalid_count,
            'chunks_with_warnings': warnings_count,
            'is_valid': is_valid,
            'errors': all_errors,
            'warnings': all_warnings,
            'suggestions': all_suggestions,
            'avg_token_count': sum(c.metadata.token_count for c in chunks) / len(chunks),
            'min_token_count': min(c.metadata.token_count for c in chunks),
            'max_token_count': max(c.metadata.token_count for c in chunks),
            'total_tokens': sum(c.metadata.token_count for c in chunks)
        }
        
        logger.info("Chunk validation completed",
                   total_chunks=len(chunks),
                   valid=valid_count,
                   invalid=invalid_count,
                   warnings=warnings_count)
        
        return summary


# Global instance
chunk_validator = ChunkValidator()
