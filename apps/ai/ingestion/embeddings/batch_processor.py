"""Batch processor for efficient embedding generation."""
from typing import List, Dict, Optional, Callable
from dataclasses import dataclass
import numpy as np
from ingestion.embeddings.embedding_service import embedding_service
from utils import logger


@dataclass
class BatchResult:
    """Result of batch processing."""
    total: int
    successful: int
    failed: int
    embeddings: Dict[int, np.ndarray]
    errors: Dict[int, str]


class BatchProcessor:
    """
    Batch processor for efficient embedding generation.
    
    Features:
    - Parallel batch processing
    - Error handling per item
    - Progress tracking
    - Retry mechanism
    """
    
    def __init__(
        self,
        batch_size: Optional[int] = None,
        max_retries: int = 3
    ):
        """
        Initialize batch processor.
        
        Args:
            batch_size: Batch size (default from embedding_service)
            max_retries: Maximum retry attempts for failed items
        """
        self.batch_size = batch_size or embedding_service.batch_size
        self.max_retries = max_retries
        
        logger.info("Batch processor initialized",
                   batch_size=self.batch_size,
                   max_retries=max_retries)
    
    def process_batch(
        self,
        texts: List[str],
        use_cache: bool = True,
        normalize: bool = True,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> BatchResult:
        """
        Process batch of texts and generate embeddings.
        
        Args:
            texts: List of texts to embed
            use_cache: Use cached embeddings
            normalize: Normalize embeddings
            progress_callback: Callback function(current, total) for progress updates
            
        Returns:
            BatchResult with embeddings and errors
        """
        if not texts:
            return BatchResult(0, 0, 0, {}, {})
        
        total = len(texts)
        embeddings = {}
        errors = {}
        
        logger.info("Starting batch processing", total_texts=total, batch_size=self.batch_size)
        
        # Process in batches
        for batch_start in range(0, total, self.batch_size):
            batch_end = min(batch_start + self.batch_size, total)
            batch_texts = texts[batch_start:batch_end]
            batch_indices = list(range(batch_start, batch_end))
            
            logger.debug("Processing batch",
                        batch_start=batch_start,
                        batch_end=batch_end,
                        batch_size=len(batch_texts))
            
            try:
                # Generate embeddings for batch
                batch_embeddings = embedding_service.generate_embeddings(
                    batch_texts,
                    use_cache=use_cache,
                    normalize=normalize,
                    show_progress=False
                )
                
                # Store results
                for idx, embedding in zip(batch_indices, batch_embeddings):
                    embeddings[idx] = embedding
                
                # Update progress
                if progress_callback:
                    progress_callback(batch_end, total)
            
            except Exception as e:
                logger.error("Batch processing failed",
                           batch_start=batch_start,
                           batch_end=batch_end,
                           error=str(e))
                
                # Try processing items individually
                for idx, text in zip(batch_indices, batch_texts):
                    try:
                        embedding = embedding_service.generate_embedding(
                            text,
                            use_cache=use_cache,
                            normalize=normalize
                        )
                        embeddings[idx] = embedding
                    
                    except Exception as item_error:
                        logger.error("Failed to process text",
                                   index=idx,
                                   error=str(item_error))
                        errors[idx] = str(item_error)
                    
                    # Update progress
                    if progress_callback:
                        progress_callback(idx + 1, total)
        
        successful = len(embeddings)
        failed = len(errors)
        
        logger.info("Batch processing completed",
                   total=total,
                   successful=successful,
                   failed=failed)
        
        return BatchResult(
            total=total,
            successful=successful,
            failed=failed,
            embeddings=embeddings,
            errors=errors
        )
    
    def process_with_retry(
        self,
        texts: List[str],
        use_cache: bool = True,
        normalize: bool = True,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> BatchResult:
        """
        Process batch with retry mechanism for failed items.
        
        Args:
            texts: List of texts to embed
            use_cache: Use cached embeddings
            normalize: Normalize embeddings
            progress_callback: Progress callback
            
        Returns:
            BatchResult with embeddings and errors
        """
        result = self.process_batch(texts, use_cache, normalize, progress_callback)
        
        # Retry failed items
        retry_count = 0
        while result.errors and retry_count < self.max_retries:
            retry_count += 1
            
            logger.info("Retrying failed items",
                       retry_count=retry_count,
                       failed_count=len(result.errors))
            
            # Get failed texts
            failed_indices = list(result.errors.keys())
            failed_texts = [texts[i] for i in failed_indices]
            
            # Clear previous errors
            result.errors.clear()
            
            # Process failed items
            for idx, text in zip(failed_indices, failed_texts):
                try:
                    embedding = embedding_service.generate_embedding(
                        text,
                        use_cache=use_cache,
                        normalize=normalize
                    )
                    result.embeddings[idx] = embedding
                    result.successful += 1
                
                except Exception as e:
                    logger.error("Retry failed for text",
                               index=idx,
                               retry=retry_count,
                               error=str(e))
                    result.errors[idx] = str(e)
        
        result.failed = len(result.errors)
        
        if result.errors:
            logger.warning("Batch processing completed with failures",
                          total=result.total,
                          successful=result.successful,
                          failed=result.failed,
                          retries=retry_count)
        else:
            logger.info("Batch processing completed successfully after retries",
                       total=result.total,
                       retries=retry_count)
        
        return result
    
    def process_streaming(
        self,
        texts: List[str],
        use_cache: bool = True,
        normalize: bool = True
    ):
        """
        Process texts with streaming (yields results as they are computed).
        
        Args:
            texts: List of texts to embed
            use_cache: Use cached embeddings
            normalize: Normalize embeddings
            
        Yields:
            (index, embedding, error) tuples
        """
        for idx, text in enumerate(texts):
            try:
                embedding = embedding_service.generate_embedding(
                    text,
                    use_cache=use_cache,
                    normalize=normalize
                )
                yield idx, embedding, None
            
            except Exception as e:
                logger.error("Failed to process text",
                           index=idx,
                           error=str(e))
                yield idx, None, str(e)


# Global instance
batch_processor = BatchProcessor()
