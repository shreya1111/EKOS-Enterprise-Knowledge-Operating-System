"""Debug chunking issue."""
import sys
sys.path.insert(0, '.')

from ingestion.chunking import semantic_chunker, token_counter

document_text = """
# Introduction

This is the introduction section with important content.
It has multiple paragraphs and should definitely be chunked.
This text is long enough to create at least one chunk.
Let me add more content here to make sure we have enough tokens.
This should be sufficient for chunking purposes.

## Background

The background section provides context.
More details here about the background.
Additional information to ensure proper chunking.
"""

print(f"Document length: {len(document_text)} characters")
print(f"Document tokens: {token_counter.count_tokens(document_text)}")
print("\nAttempting to chunk...")

chunks = semantic_chunker.chunk_document(
    text=document_text,
    document_id="test-doc",
    metadata={}
)

print(f"Chunks returned: {len(chunks)}")

if chunks:
    for i, chunk in enumerate(chunks):
        print(f"\nChunk {i}:")
        print(f"  Tokens: {chunk.metadata.token_count}")
        print(f"  Text preview: {chunk.text[:100]}...")
else:
    print("\n❌ NO CHUNKS CREATED!")
    print("\nChecking preprocessed text...")
    
    # Test preprocessing
    processed = semantic_chunker._preprocess_text(document_text)
    print(f"Processed text length: {len(processed)}")
    print(f"Processed tokens: {token_counter.count_tokens(processed)}")
    
    # Test splitter directly
    print("\nTesting splitter directly...")
    raw_chunks = semantic_chunker.splitter.split_text(processed)
    print(f"Raw chunks from splitter: {len(raw_chunks)}")
    
    if raw_chunks:
        for i, rc in enumerate(raw_chunks[:3]):
            print(f"  Raw chunk {i}: {token_counter.count_tokens(rc)} tokens")
