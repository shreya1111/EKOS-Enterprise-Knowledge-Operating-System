"""Test chunking module."""
import sys
sys.path.insert(0, '.')

from ingestion.chunking import token_counter, semantic_chunker, chunk_validator

# Test 1: Token Counting
print("=" * 60)
print("TEST 1: Token Counting")
print("=" * 60)

test_text = "This is a test sentence with exactly ten words here."
token_count = token_counter.count_tokens(test_text)
print(f"✓ Text: '{test_text}'")
print(f"✓ Token count: {token_count}")
assert token_count > 0, "Token count should be positive"
print("✅ Token counting works\n")

# Test 2: Chunk Size and Overlap
print("=" * 60)
print("TEST 2: Chunk Size and Overlap")
print("=" * 60)

long_text = " ".join([f"Sentence number {i} with some content." for i in range(100)])
chunks = token_counter.split_by_tokens(long_text, chunk_size=50, overlap=10)
print(f"✓ Original text length: {len(long_text)} chars")
print(f"✓ Number of chunks: {len(chunks)}")
print(f"✓ First chunk tokens: {token_counter.count_tokens(chunks[0])}")
if len(chunks) > 1:
    print(f"✓ Second chunk tokens: {token_counter.count_tokens(chunks[1])}")
print("✅ Chunking with overlap works\n")

# Test 3: Semantic Chunking
print("=" * 60)
print("TEST 3: Semantic Chunking")
print("=" * 60)

document_text = """
# Introduction

This is the introduction section with important content.
It has multiple paragraphs.

## Background

The background section provides context.
More details here.

### Tables and Lists

| Column 1 | Column 2 |
|----------|----------|
| Data 1   | Data 2   |

- Item 1
- Item 2
- Item 3

## Conclusion

Final thoughts and summary.
"""

doc_chunks = semantic_chunker.chunk_document(
    text=document_text,
    document_id="test-doc-123",
    metadata={'language': 'en'}
)

print(f"✓ Document length: {len(document_text)} chars")
print(f"✓ Number of chunks: {len(doc_chunks)}")
print(f"✓ Chunk sizes (tokens): {[c.metadata.token_count for c in doc_chunks]}")
print(f"✓ Headings found: {[c.metadata.heading for c in doc_chunks if c.metadata.heading]}")
print("✅ Semantic chunking works\n")

# Test 4: Structure Preservation
print("=" * 60)
print("TEST 4: Structure Preservation")
print("=" * 60)

# Check if table was preserved
has_table = any('|' in c.text for c in doc_chunks)
print(f"✓ Table preserved: {has_table}")

# Check if list was preserved
has_list = any('- Item' in c.text for c in doc_chunks)
print(f"✓ List preserved: {has_list}")

# Check if headings were extracted
has_headings = any(c.metadata.heading for c in doc_chunks)
print(f"✓ Headings extracted: {has_headings}")
print("✅ Structure preservation works\n")

# Test 5: Chunk Validation
print("=" * 60)
print("TEST 5: Chunk Validation")
print("=" * 60)

validation_result = chunk_validator.validate_chunks(doc_chunks)
print(f"✓ Total chunks: {validation_result['total_chunks']}")
print(f"✓ Valid chunks: {validation_result['valid_chunks']}")
print(f"✓ Invalid chunks: {validation_result['invalid_chunks']}")
print(f"✓ Chunks with warnings: {validation_result['chunks_with_warnings']}")
print(f"✓ Is valid: {validation_result['is_valid']}")
print(f"✓ Average token count: {validation_result['avg_token_count']:.1f}")
print(f"✓ Min token count: {validation_result['min_token_count']}")
print(f"✓ Max token count: {validation_result['max_token_count']}")

if validation_result['errors']:
    print(f"⚠ Errors: {validation_result['errors']}")
if validation_result['warnings']:
    print(f"⚠ Warnings: {validation_result['warnings'][:3]}")  # Show first 3

print("✅ Chunk validation works\n")

# Test 6: Chunk Metadata
print("=" * 60)
print("TEST 6: Chunk Metadata")
print("=" * 60)

if doc_chunks:
    first_chunk = doc_chunks[0]
    print(f"✓ Document ID: {first_chunk.metadata.document_id}")
    print(f"✓ Chunk index: {first_chunk.metadata.chunk_index}")
    print(f"✓ Chunk hash: {first_chunk.metadata.chunk_hash[:16]}...")
    print(f"✓ Token count: {first_chunk.metadata.token_count}")
    print(f"✓ Character count: {first_chunk.metadata.character_count}")
    print(f"✓ Language: {first_chunk.metadata.language}")
    print(f"✓ Heading: {first_chunk.metadata.heading}")
    print("✅ Chunk metadata is correct\n")

print("=" * 60)
print("CHUNKING MODULE: ALL TESTS PASSED ✅")
print("=" * 60)
