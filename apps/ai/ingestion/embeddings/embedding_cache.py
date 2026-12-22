"""Embedding cache for reducing redundant computations."""
import hashlib
import tempfile
from typing import Optional, List
import numpy as np
from pathlib import Path
from utils import logger, settings


class EmbeddingCache:
    """
    Cache for storing and retrieving embeddings.
    
    Uses file-based cache with SHA256 hash keys.
    """
    
    def __init__(self, cache_dir: Optional[str] = None):
        """
        Initialize embedding cache.
        
        Args:
            cache_dir: Directory for cache files (default: ./storage/embedding_cache)
        """
        self.cache_dir = Path(cache_dir or "./storage/embedding_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        self.hits = 0
        self.misses = 0
        
        logger.info("Embedding cache initialized", cache_dir=str(self.cache_dir))
    
    def _get_cache_key(self, text: str, model: str) -> str:
        """
        Generate cache key for text and model.
        
        Args:
            text: Text content
            model: Model name
            
        Returns:
            SHA256 hash as cache key
        """
        content = f"{model}:{text}"
        return hashlib.sha256(content.encode()).hexdigest()
    
    def _get_cache_path(self, cache_key: str) -> Path:
        """Get file path for cache key."""
        # Use first 2 chars for subdirectory to avoid too many files in one directory
        subdir = cache_key[:2]
        cache_subdir = self.cache_dir / subdir
        cache_subdir.mkdir(exist_ok=True)
        return cache_subdir / f"{cache_key}.npy"
    
    def get(self, text: str, model: str) -> Optional[np.ndarray]:
        """
        Retrieve embedding from cache.
        
        Args:
            text: Text content
            model: Model name
            
        Returns:
            Cached embedding or None if not found
        """
        cache_key = self._get_cache_key(text, model)
        cache_path = self._get_cache_path(cache_key)
        
        if cache_path.exists():
            try:
                with open(cache_path, 'rb') as f:
                    embedding = np.load(f, allow_pickle=False)
                
                self.hits += 1
                return embedding
            
            except Exception as e:
                logger.error("Failed to load cached embedding",
                           cache_key=cache_key,
                           error=str(e))
                # Delete corrupted cache file
                try:
                    cache_path.unlink()
                except:
                    pass
        
        self.misses += 1
        return None
    
    def set(self, text: str, model: str, embedding: np.ndarray):
        """
        Store embedding in cache.
        
        Args:
            text: Text content
            model: Model name
            embedding: Embedding vector
        """
        cache_key = self._get_cache_key(text, model)
        cache_path = self._get_cache_path(cache_key)
        
        try:
            with tempfile.NamedTemporaryFile(dir=cache_path.parent, delete=False) as f:
                np.save(f, embedding, allow_pickle=False)
            Path(f.name).replace(cache_path)
        
        except Exception as e:
            logger.error("Failed to cache embedding",
                        cache_key=cache_key,
                        error=str(e))
    
    def get_batch(self, texts: List[str], model: str) -> tuple:
        """
        Retrieve multiple embeddings from cache.
        
        Args:
            texts: List of texts
            model: Model name
            
        Returns:
            Tuple of (cached_embeddings, missing_indices)
        """
        cached = {}
        missing_indices = []
        
        for idx, text in enumerate(texts):
            embedding = self.get(text, model)
            if embedding is not None:
                cached[idx] = embedding
            else:
                missing_indices.append(idx)
        
        return cached, missing_indices
    
    def set_batch(self, texts: List[str], model: str, embeddings: List[np.ndarray]):
        """
        Store multiple embeddings in cache.
        
        Args:
            texts: List of texts
            model: Model name
            embeddings: List of embedding vectors
        """
        for text, embedding in zip(texts, embeddings):
            self.set(text, model, embedding)
    
    def clear(self):
        """Clear all cached embeddings."""
        try:
            import shutil
            shutil.rmtree(self.cache_dir)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            
            self.hits = 0
            self.misses = 0
            
            logger.info("Embedding cache cleared")
        
        except Exception as e:
            logger.error("Failed to clear embedding cache", error=str(e))
    
    def get_stats(self) -> dict:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache stats
        """
        total_requests = self.hits + self.misses
        hit_rate = (self.hits / total_requests * 100) if total_requests > 0 else 0
        
        # Count cache files
        cache_file_count = sum(1 for _ in self.cache_dir.rglob('*.npy'))
        
        return {
            'hits': self.hits,
            'misses': self.misses,
            'total_requests': total_requests,
            'hit_rate': hit_rate,
            'cache_file_count': cache_file_count,
            'cache_dir': str(self.cache_dir)
        }


# Global instance
embedding_cache = EmbeddingCache()
