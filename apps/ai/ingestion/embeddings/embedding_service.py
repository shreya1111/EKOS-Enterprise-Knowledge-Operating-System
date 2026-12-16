"""Embedding generation service using BAAI/bge-large-en-v1.5."""
from typing import List, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
import torch
from ingestion.embeddings.gpu_detector import gpu_detector
from ingestion.embeddings.embedding_cache import embedding_cache
from utils import logger, settings


class EmbeddingService:
    """
    Embedding generation service.
    
    Uses BAAI/bge-large-en-v1.5 model with:
    - GPU acceleration (if available)
    - CPU fallback
    - Batch processing
    - Caching
    - Retry mechanism
    """
    
    def __init__(
        self,
        model_name: Optional[str] = None,
        batch_size: Optional[int] = None,
        device: Optional[str] = None
    ):
        """
        Initialize embedding service.
        
        Args:
            model_name: Model name (default from settings)
            batch_size: Batch size (default from settings)
            device: Device ('cuda', 'cpu', or auto-detect)
        """
        self.model_name = model_name or settings.embedding_model
        self.batch_size = batch_size or settings.embedding_batch_size
        
        # Determine device
        if device:
            self.device = torch.device(device)
        else:
            self.device = gpu_detector.get_device()
        
        # Load model
        logger.info("Loading embedding model", model=self.model_name, device=str(self.device))
        
        try:
            self.model = SentenceTransformer(self.model_name, device=str(self.device))
            # Use new method name to avoid FutureWarning
            if hasattr(self.model, 'get_embedding_dimension'):
                self.dimension = self.model.get_embedding_dimension()
            else:
                self.dimension = self.model.get_sentence_embedding_dimension()
            
            logger.info("Embedding model loaded successfully",
                       model=self.model_name,
                       dimension=self.dimension,
                       device=str(self.device))
        
        except Exception as e:
            logger.error("Failed to load embedding model", error=str(e))
            raise
    
    def generate_embedding(
        self,
        text: str,
        use_cache: bool = True,
        normalize: bool = True
    ) -> np.ndarray:
        """
        Generate embedding for single text.
        
        Args:
            text: Text to embed
            use_cache: Use cached embedding if available
            normalize: Normalize embedding vector
            
        Returns:
            Embedding vector (numpy array)
        """
        if not text or not text.strip():
            logger.warning("Empty text provided for embedding")
            return np.zeros(self.dimension)
        
        # Check cache
        if use_cache:
            cached = embedding_cache.get(text, self.model_name)
            if cached is not None:
                return cached
        
        # Generate embedding
        try:
            embedding = self.model.encode(
                text,
                normalize_embeddings=normalize,
                convert_to_numpy=True,
                show_progress_bar=False
            )
            
            # Cache result
            if use_cache:
                embedding_cache.set(text, self.model_name, embedding)
            
            return embedding
        
        except Exception as e:
            logger.error("Failed to generate embedding", error=str(e))
            raise
    
    def generate_embeddings(
        self,
        texts: List[str],
        use_cache: bool = True,
        normalize: bool = True,
        show_progress: bool = False
    ) -> List[np.ndarray]:
        """
        Generate embeddings for multiple texts (batch processing).
        
        Args:
            texts: List of texts to embed
            use_cache: Use cached embeddings if available
            normalize: Normalize embedding vectors
            show_progress: Show progress bar
            
        Returns:
            List of embedding vectors
        """
        if not texts:
            logger.warning("Empty text list provided for embeddings")
            return []
        
        # Check cache for batch
        if use_cache:
            cached_embeddings, missing_indices = embedding_cache.get_batch(texts, self.model_name)
            
            if not missing_indices:
                # All embeddings cached
                logger.info("All embeddings retrieved from cache", count=len(texts))
                return [cached_embeddings[i] for i in range(len(texts))]
            
            # Generate embeddings for missing texts
            missing_texts = [texts[i] for i in missing_indices]
        else:
            cached_embeddings = {}
            missing_indices = list(range(len(texts)))
            missing_texts = texts
        
        # Generate embeddings in batches
        try:
            new_embeddings = self.model.encode(
                missing_texts,
                batch_size=self.batch_size,
                normalize_embeddings=normalize,
                convert_to_numpy=True,
                show_progress_bar=show_progress
            )
            
            # Cache new embeddings
            if use_cache:
                embedding_cache.set_batch(missing_texts, self.model_name, new_embeddings)
            
            # Combine cached and new embeddings in correct order
            all_embeddings = []
            new_idx = 0
            
            for i in range(len(texts)):
                if i in cached_embeddings:
                    all_embeddings.append(cached_embeddings[i])
                else:
                    all_embeddings.append(new_embeddings[new_idx])
                    new_idx += 1
            
            logger.info("Embeddings generated",
                       total=len(texts),
                       cached=len(cached_embeddings),
                       generated=len(missing_texts))
            
            return all_embeddings
        
        except Exception as e:
            logger.error("Failed to generate batch embeddings", error=str(e))
            raise
    
    def generate_embeddings_streaming(
        self,
        texts: List[str],
        use_cache: bool = True,
        normalize: bool = True
    ):
        """
        Generate embeddings with streaming (yields embeddings as they are computed).
        
        Args:
            texts: List of texts to embed
            use_cache: Use cached embeddings if available
            normalize: Normalize embedding vectors
            
        Yields:
            (index, embedding) tuples
        """
        for i, text in enumerate(texts):
            try:
                embedding = self.generate_embedding(text, use_cache, normalize)
                yield i, embedding
            
            except Exception as e:
                logger.error("Failed to generate embedding for text",
                           index=i,
                           error=str(e))
                yield i, None
    
    def get_dimension(self) -> int:
        """Get embedding dimension."""
        return self.dimension
    
    def get_model_info(self) -> dict:
        """
        Get model information.
        
        Returns:
            Dictionary with model details
        """
        return {
            'model_name': self.model_name,
            'dimension': self.dimension,
            'batch_size': self.batch_size,
            'device': str(self.device),
            'device_info': gpu_detector.get_device_info(),
            'cache_stats': embedding_cache.get_stats()
        }
    
    def clear_cache(self):
        """Clear embedding cache."""
        embedding_cache.clear()
        gpu_detector.clear_cache()


# Global instance
embedding_service = EmbeddingService()
