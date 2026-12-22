"""Tests for embeddings module."""
import pytest
import numpy as np
import sys
sys.path.insert(0, '..')

from ingestion.embeddings import embedding_service, batch_processor, embedding_cache, gpu_detector


class TestGPUDetector:
    """Test GPU detection."""
    
    def test_get_device(self):
        """Test device detection."""
        device = gpu_detector.get_device()
        assert device is not None
        assert str(device) in ['cpu', 'cuda', 'cuda:0', 'mps']
    
    def test_device_info(self):
        """Test device information."""
        info = gpu_detector.get_device_info()
        assert 'device' in info
        assert 'device_name' in info
        assert 'device_type' in info


class TestEmbeddingService:
    """Test embedding service."""
    
    def test_model_loaded(self):
        """Test model is loaded."""
        assert embedding_service.model is not None
        assert embedding_service.model_name == "BAAI/bge-large-en-v1.5"
        assert embedding_service.get_dimension() == 1024
    
    def test_generate_embedding(self):
        """Test single embedding generation."""
        text = "This is a test sentence."
        embedding = embedding_service.generate_embedding(text, use_cache=False)
        
        assert embedding is not None
        assert len(embedding) == 1024
        assert isinstance(embedding, np.ndarray)
    
    def test_generate_embeddings_batch(self):
        """Test batch embedding generation."""
        texts = [f"Test sentence {i}" for i in range(5)]
        embeddings = embedding_service.generate_embeddings(texts, use_cache=False)
        
        assert len(embeddings) == 5
        for emb in embeddings:
            assert len(emb) == 1024
    
    def test_empty_text(self):
        """Test embedding generation with empty text."""
        embedding = embedding_service.generate_embedding("", use_cache=False)
        assert len(embedding) == 1024
        # Should return zero vector
        assert np.allclose(embedding, np.zeros(1024))


class TestEmbeddingCache:
    """Test embedding cache."""
    
    def test_cache_set_get(self):
        """Test cache set and get."""
        text = "Cache test text unique xyz"
        model = "test-model"
        embedding = np.random.rand(1024)
        
        # Set
        embedding_cache.set(text, model, embedding)
        
        # Get
        cached = embedding_cache.get(text, model)
        assert cached is not None
        assert np.array_equal(cached, embedding)
    
    def test_cache_miss(self):
        """Test cache miss."""
        cached = embedding_cache.get("nonexistent text xyz", "model")
        assert cached is None
    
    def test_cache_stats(self):
        """Test cache statistics."""
        stats = embedding_cache.get_stats()
        assert 'hits' in stats
        assert 'misses' in stats
        assert 'total_requests' in stats
        assert 'hit_rate' in stats


class TestBatchProcessor:
    """Test batch processor."""
    
    def test_process_batch(self):
        """Test batch processing."""
        texts = [f"Batch test {i}" for i in range(10)]
        result = batch_processor.process_batch(texts, use_cache=False)
        
        assert result.total == 10
        assert result.successful == 10
        assert result.failed == 0
        assert len(result.embeddings) == 10
    
    def test_empty_batch(self):
        """Test empty batch."""
        result = batch_processor.process_batch([], use_cache=False)
        assert result.total == 0
        assert result.successful == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
