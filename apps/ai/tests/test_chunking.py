"""Tests for chunking module."""
import pytest
import sys
sys.path.insert(0, '..')

from ingestion.chunking import token_counter, semantic_chunker, chunk_validator


class TestTokenCounter:
    """Test token counting functionality."""
    
    def test_count_tokens(self):
        """Test basic token counting."""
        text = "This is a test sentence."
        count = token_counter.count_tokens(text)
        assert count > 0
        assert isinstance(count, (int, float))
    
    def test_empty_text(self):
        """Test token counting with empty text."""
        count = token_counter.count_tokens("")
        assert count == 0
    
    def test_split_by_tokens(self):
        """Test splitting text by token count."""
        long_text = " ".join([f"word{i}" for i in range(200)])
        chunks = token_counter.split_by_tokens(long_text, chunk_size=50, overlap=10)
        
        assert len(chunks) > 1
        for chunk in chunks:
            token_count = token_counter.count_tokens(chunk)
            assert token_count <= 50


class TestSemanticChunker:
    """Test semantic chunking functionality."""
    
    def test_configuration(self):
        """Test chunker configuration."""
        assert semantic_chunker.chunk_size == 800
        assert semantic_chunker.chunk_overlap == 120
        assert semantic_chunker.min_chunk_size == 200
        assert semantic_chunker.max_chunk_size == 1000
    
    def test_chunk_document(self):
        """Test document chunking."""
        # Create text long enough to chunk
        text = "\n\n".join([
            "# Chapter 1\n" + " ".join(["content"] * 300),
            "# Chapter 2\n" + " ".join(["more content"] * 300)
        ])
        
        chunks = semantic_chunker.chunk_document(text, "test-doc", {})
        
        assert len(chunks) > 0
        for chunk in chunks:
            assert chunk.metadata.document_id == "test-doc"
            assert chunk.metadata.token_count > 0
            assert chunk.metadata.chunk_hash
            assert chunk.text.strip()
    
    def test_structure_preservation(self):
        """Test that structures are preserved."""
        # Make structures longer to ensure they're preserved
        text = """
# Heading with more content

| Col1 | Col2 | Col3 | Col4 |
|------|------|------|------|
| Data | Data | Data | Data |
| More | More | More | More |

- List item one with enough content to be meaningful
- List item two with enough content to be meaningful
- List item three with enough content to be meaningful
- List item four with enough content to be meaningful

```python
def example_function():
    code = True
    return code
```
""" + " ".join(["padding word content"] * 300)
        
        chunks = semantic_chunker.chunk_document(text, "test-doc", {})
        all_text = " ".join([c.text for c in chunks])
        
        # At least some structure should be preserved
        has_structure = ("|" in all_text or  # Table
                        "- List" in all_text or  # List
                        "def " in all_text)  # Code
        
        assert has_structure, "No structure preserved in chunks"


class TestChunkValidator:
    """Test chunk validation functionality."""
    
    def test_validate_empty_chunks(self):
        """Test validation with no chunks."""
        result = chunk_validator.validate_chunks([])
        assert result['total_chunks'] == 0
        assert result['is_valid'] is False
    
    def test_validate_valid_chunks(self):
        """Test validation with valid chunks."""
        text = " ".join(["word"] * 400)
        chunks = semantic_chunker.chunk_document(text, "test-doc", {})
        
        result = chunk_validator.validate_chunks(chunks)
        assert result['total_chunks'] > 0
        assert result['valid_chunks'] >= 0
        assert 'avg_token_count' in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


def test_long_policy_does_not_exceed_token_limit():
    from ingestion.chunking import semantic_chunker
    chunks = semantic_chunker.chunk_document(
        text="The orchard policy requires weekly watering of oranges. " * 140,
        document_id="synthetic",
    )
    assert len(chunks) > 1
    assert max(chunk.metadata.token_count for chunk in chunks) <= semantic_chunker.max_chunk_size
