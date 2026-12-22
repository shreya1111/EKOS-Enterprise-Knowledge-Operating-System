"""Comprehensive Phase 2B Testing Suite."""
import sys
sys.path.insert(0, '.')

print("\n" + "="*80)
print("PHASE 2B COMPREHENSIVE AUDIT")
print("="*80 + "\n")

# Test results tracker
test_results = {
    'passed': 0,
    'failed': 0,
    'errors': []
}

def test_pass(test_name):
    test_results['passed'] += 1
    print(f"[PASS] {test_name}")

def test_fail(test_name, reason):
    test_results['failed'] += 1
    test_results['errors'].append(f"{test_name}: {reason}")
    print(f"[FAIL] {test_name}: {reason}")

# ============================================================================
# TEST 1: CHUNKING MODULE
# ============================================================================
print("="*80)
print("TEST SUITE 1: CHUNKING MODULE")
print("="*80)

try:
    from ingestion.chunking import token_counter, semantic_chunker, chunk_validator
    test_pass("1.1 Chunking module imports")
except Exception as e:
    test_fail("1.1 Chunking module imports", str(e))
    sys.exit(1)

# 1.2 Token counting
try:
    text = "This is a test sentence."
    count = token_counter.count_tokens(text)
    assert count > 0
    test_pass(f"1.2 Token counting ({count} tokens)")
except Exception as e:
    test_fail("1.2 Token counting", str(e))

# 1.3 Chunk size configuration
try:
    assert semantic_chunker.chunk_size == 800
    assert semantic_chunker.chunk_overlap == 120
    assert semantic_chunker.min_chunk_size == 200
    assert semantic_chunker.max_chunk_size == 1000
    test_pass("1.3 Chunk size configuration (800/120/200/1000)")
except Exception as e:
    test_fail("1.3 Chunk size configuration", str(e))

# 1.4 Semantic chunking with long text
try:
    long_text = "\n\n".join([
        "# Chapter 1: Introduction\n\nThis is a comprehensive introduction " + " ".join(["word"] * 200),
        "# Chapter 2: Background\n\nDetailed background information " + " ".join(["content"] * 200),
        "## Section 2.1: Tables\n\n| Col1 | Col2 |\n|------|------|\n| A | B |",
        "## Section 2.2: Lists\n\n- Item 1\n- Item 2\n- Item 3",
        "```python\ncode_block = True\n```",
        "# Chapter 3: Conclusion\n\nFinal thoughts " + " ".join(["summary"] * 150)
    ])
    
    chunks = semantic_chunker.chunk_document(long_text, "test-doc", {})
    assert len(chunks) > 0
    test_pass(f"1.4 Semantic chunking ({len(chunks)} chunks created)")
    
    # Verify chunk metadata
    for chunk in chunks:
        assert chunk.metadata.document_id == "test-doc"
        assert chunk.metadata.token_count > 0
        assert chunk.metadata.chunk_hash
    test_pass("1.5 Chunk metadata validation")
    
    # Check structure preservation
    all_text = " ".join([c.text for c in chunks])
    has_table = "|" in all_text
    has_list = "- Item" in all_text
    has_code = "code_block" in all_text
    
    if has_table and has_list and has_code:
        test_pass("1.6 Structure preservation (tables/lists/code)")
    else:
        test_fail("1.6 Structure preservation", f"table={has_table}, list={has_list}, code={has_code}")
    
except Exception as e:
    test_fail("1.4-1.6 Semantic chunking", str(e))

# 1.7 Chunk validation
try:
    validation = chunk_validator.validate_chunks(chunks)
    assert 'total_chunks' in validation
    assert 'valid_chunks' in validation
    test_pass(f"1.7 Chunk validation ({validation['valid_chunks']}/{validation['total_chunks']} valid)")
except Exception as e:
    test_fail("1.7 Chunk validation", str(e))

# ============================================================================
# TEST 2: EMBEDDINGS MODULE
# ============================================================================
print("\n" + "="*80)
print("TEST SUITE 2: EMBEDDINGS MODULE")
print("="*80)

try:
    from ingestion.embeddings import embedding_service, gpu_detector, embedding_cache, batch_processor
    test_pass("2.1 Embeddings module imports")
except Exception as e:
    test_fail("2.1 Embeddings module imports", str(e))
    sys.exit(1)

# 2.2 GPU Detection
try:
    device = gpu_detector.get_device()
    device_info = gpu_detector.get_device_info()
    test_pass(f"2.2 GPU detection ({device_info['device_type']})")
except Exception as e:
    test_fail("2.2 GPU detection", str(e))

# 2.3 Model loaded
try:
    model_name = embedding_service.model_name
    dimension = embedding_service.get_dimension()
    assert "bge-large" in model_name.lower()
    assert dimension == 1024
    test_pass(f"2.3 Model loaded ({model_name}, dim={dimension})")
except Exception as e:
    test_fail("2.3 Model loaded", str(e))

# 2.4 Single embedding generation
try:
    test_text = "This is a test sentence for embedding."
    embedding = embedding_service.generate_embedding(test_text, use_cache=False)
    assert embedding is not None
    assert len(embedding) == 1024
    test_pass(f"2.4 Single embedding generation (dim={len(embedding)})")
except Exception as e:
    test_fail("2.4 Single embedding generation", str(e))

# 2.5 Embedding cache
try:
    # First call (cache miss)
    cache_stats_before = embedding_cache.get_stats()
    emb1 = embedding_service.generate_embedding("Cache test text", use_cache=True)
    
    # Second call (cache hit)
    emb2 = embedding_service.generate_embedding("Cache test text", use_cache=True)
    cache_stats_after = embedding_cache.get_stats()
    
    # Verify cache hit increased
    assert cache_stats_after['hits'] > cache_stats_before['hits']
    test_pass(f"2.5 Embedding cache (hit_rate={cache_stats_after['hit_rate']:.1f}%)")
except Exception as e:
    test_fail("2.5 Embedding cache", str(e))

# 2.6 Batch processing
try:
    texts = [f"Test sentence number {i}" for i in range(10)]
    result = batch_processor.process_batch(texts, use_cache=False)
    assert result.successful == 10
    assert result.failed == 0
    test_pass(f"2.6 Batch processing ({result.successful}/{result.total} successful)")
except Exception as e:
    test_fail("2.6 Batch processing", str(e))

# ============================================================================
# TEST 3: CHROMADB MODULE
# ============================================================================
print("\n" + "="*80)
print("TEST SUITE 3: VECTOR DATABASE (ChromaDB)")
print("="*80)

try:
    from ingestion.vectordb import chroma_client, collection_manager, vector_crud
    test_pass("3.1 VectorDB module imports")
except Exception as e:
    test_fail("3.1 VectorDB module imports", str(e))
    sys.exit(1)

# 3.2 ChromaDB connection
try:
    collections = chroma_client.list_collections()
    test_pass(f"3.2 ChromaDB connection ({len(collections)} collections)")
except Exception as e:
    test_fail("3.2 ChromaDB connection", str(e))

# 3.3 Create collection
try:
    test_org = "test-org-123"
    collection = collection_manager.create_organization_collection(test_org)
    assert collection is not None
    test_pass(f"3.3 Create collection (org={test_org})")
except Exception as e:
    test_fail("3.3 Create collection", str(e))

# 3.4 Insert vectors
try:
    import numpy as np
    test_ids = ["vec1", "vec2", "vec3"]
    test_embeddings = [np.random.rand(1024) for _ in range(3)]
    test_docs = ["doc1 text", "doc2 text", "doc3 text"]
    test_metadata = [{"doc_id": f"d{i}", "org_id": test_org} for i in range(3)]
    
    collection_name = collection_manager.get_collection_name(test_org)
    chroma_client.add_embeddings(
        collection_name=collection_name,
        ids=test_ids,
        embeddings=test_embeddings,
        documents=test_docs,
        metadatas=test_metadata
    )
    test_pass("3.4 Insert vectors (3 vectors)")
except Exception as e:
    test_fail("3.4 Insert vectors", str(e))

# 3.5 Query vectors
try:
    query_emb = np.random.rand(1024)
    results = chroma_client.query(
        collection_name=collection_name,
        query_embeddings=[query_emb],
        n_results=2
    )
    assert 'ids' in results
    test_pass(f"3.5 Query vectors ({len(results['ids'][0])} results)")
except Exception as e:
    test_fail("3.5 Query vectors", str(e))

# 3.6 Delete vectors
try:
    chroma_client.delete_embeddings(collection_name, ["vec1"])
    test_pass("3.6 Delete vectors")
except Exception as e:
    test_fail("3.6 Delete vectors", str(e))

# 3.7 Collection stats
try:
    stats = collection_manager.get_collection_stats(test_org)
    assert 'exists' in stats
    test_pass(f"3.7 Collection stats (count={stats.get('count', 0)})")
except Exception as e:
    test_fail("3.7 Collection stats", str(e))

# 3.8 Organization isolation
try:
    col_name = collection_manager.get_collection_name(test_org)
    assert test_org.replace('-', '_') in col_name
    test_pass("3.8 Organization isolation")
except Exception as e:
    test_fail("3.8 Organization isolation", str(e))

# Cleanup
try:
    collection_manager.delete_organization_collection(test_org)
    test_pass("3.9 Delete collection")
except Exception as e:
    test_fail("3.9 Delete collection", str(e))

# ============================================================================
# TEST 4: DATABASE MODELS
# ============================================================================
print("\n" + "="*80)
print("TEST SUITE 4: DATABASE MODELS")
print("="*80)

try:
    from models import Document, DocumentChunk, Embedding, ProcessingStatus
    test_pass("4.1 Database models import")
except Exception as e:
    test_fail("4.1 Database models import", str(e))

# 4.2 Verify ProcessingStatus enum
try:
    assert hasattr(ProcessingStatus, 'CHUNKING')
    assert hasattr(ProcessingStatus, 'EMBEDDING')
    assert hasattr(ProcessingStatus, 'INDEXING')
    test_pass("4.2 ProcessingStatus enum (CHUNKING/EMBEDDING/INDEXING)")
except Exception as e:
    test_fail("4.2 ProcessingStatus enum", str(e))

# 4.3 DocumentChunk model
try:
    assert hasattr(DocumentChunk, 'chunk_text')
    assert hasattr(DocumentChunk, 'chunk_index')
    assert hasattr(DocumentChunk, 'token_count')
    assert hasattr(DocumentChunk, 'embedding_id')
    assert hasattr(DocumentChunk, 'embedded')
    test_pass("4.3 DocumentChunk model fields")
except Exception as e:
    test_fail("4.3 DocumentChunk model fields", str(e))

# 4.4 Embedding model
try:
    assert hasattr(Embedding, 'chunk_id')
    assert hasattr(Embedding, 'document_id')
    assert hasattr(Embedding, 'model')
    assert hasattr(Embedding, 'dimension')
    assert hasattr(Embedding, 'vector_id')
    test_pass("4.4 Embedding model fields")
except Exception as e:
    test_fail("4.4 Embedding model fields", str(e))

# ============================================================================
# TEST 5: CELERY TASKS
# ============================================================================
print("\n" + "="*80)
print("TEST SUITE 5: CELERY TASKS")
print("="*80)

try:
    from workers.document_tasks import (
        process_document_task,
        chunk_document_task,
        generate_embeddings_task,
        index_embeddings_task
    )
    test_pass("5.1 Celery tasks import")
except Exception as e:
    test_fail("5.1 Celery tasks import", str(e))

# 5.2 Verify task names
try:
    from workers.celery_app import celery_app
    registered_tasks = list(celery_app.tasks.keys())
    
    required_tasks = ['process_document', 'chunk_document', 'generate_embeddings', 'index_embeddings']
    for task_name in required_tasks:
        if any(task_name in t for t in registered_tasks):
            test_pass(f"5.2.{required_tasks.index(task_name)+1} Task registered: {task_name}")
        else:
            test_fail(f"5.2.{required_tasks.index(task_name)+1} Task missing", task_name)
except Exception as e:
    test_fail("5.2 Task registration", str(e))

# ============================================================================
# TEST 6: API ROUTES
# ============================================================================
print("\n" + "="*80)
print("TEST SUITE 6: API ROUTES")
print("="*80)

try:
    from api.routes import chunks, embeddings
    test_pass("6.1 API routes import")
except Exception as e:
    test_fail("6.1 API routes import", str(e))

# 6.2 Verify FastAPI app
try:
    from api.main import app
    routes = [r.path for r in app.routes if hasattr(r, 'path')]
    
    expected_routes = [
        '/api/v1/documents/{document_id}/chunks',
        '/api/v1/documents/{document_id}/embeddings',
        '/api/v1/documents/{document_id}/reindex',
        '/api/v1/vector/search',
        '/api/v1/vector/collections'
    ]
    
    for route in expected_routes:
        if route in routes or any(route.replace('{document_id}', '{id}') in r for r in routes):
            test_pass(f"6.2 Route exists: {route}")
        else:
            test_fail(f"6.2 Route missing", route)
            
except Exception as e:
    test_fail("6.2 API routes verification", str(e))

# ============================================================================
# FINAL REPORT
# ============================================================================
print("\n" + "="*80)
print("FINAL TEST REPORT")
print("="*80)

total_tests = test_results['passed'] + test_results['failed']
pass_rate = (test_results['passed'] / total_tests * 100) if total_tests > 0 else 0

print(f"\n[PASS] Tests Passed: {test_results['passed']}")
print(f"[FAIL] Tests Failed: {test_results['failed']}")
print(f"[INFO] Pass Rate: {pass_rate:.1f}%")
print(f"[INFO] Total Tests: {total_tests}")

if test_results['errors']:
    print(f"\n[WARN] ERRORS ({len(test_results['errors'])}):")
    for error in test_results['errors']:
        print(f"   - {error}")

print("\n" + "="*80)
if test_results['failed'] == 0:
    print("[PASS] ALL TESTS PASSED")
else:
    print(f"[FAIL] {test_results['failed']} TESTS FAILED")
print("="*80 + "\n")

sys.exit(0 if test_results['failed'] == 0 else 1)
