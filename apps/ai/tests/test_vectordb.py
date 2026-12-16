"""Tests for vector database module."""
import pytest
import numpy as np
import sys
sys.path.insert(0, '..')

from ingestion.vectordb import chroma_client, collection_manager


class TestChromaClient:
    """Test ChromaDB client."""
    
    def test_connection(self):
        """Test ChromaDB connection."""
        collections = chroma_client.list_collections()
        assert isinstance(collections, list)
    
    def test_create_collection(self):
        """Test collection creation."""
        test_name = "test_collection_xyz"
        
        # Clean up if exists
        try:
            chroma_client.delete_collection(test_name)
        except:
            pass
        
        # Create with metadata
        collection = chroma_client.create_collection(
            test_name, 
            metadata={'test': 'true', 'purpose': 'unit_test'},
            get_or_create=False
        )
        assert collection is not None
        
        # Verify
        collections = chroma_client.list_collections()
        assert test_name in collections
        
        # Cleanup
        chroma_client.delete_collection(test_name)
    
    def test_add_and_query_embeddings(self):
        """Test adding and querying embeddings."""
        test_name = "test_query_xyz"
        
        try:
            chroma_client.delete_collection(test_name)
        except:
            pass
        
        # Create collection
        collection = chroma_client.create_collection(test_name)
        
        # Add embeddings
        ids = ["vec1", "vec2", "vec3"]
        embeddings = [np.random.rand(1024) for _ in range(3)]
        documents = ["doc1", "doc2", "doc3"]
        metadatas = [{"idx": i} for i in range(3)]
        
        chroma_client.add_embeddings(
            collection_name=test_name,
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )
        
        # Query
        query_emb = np.random.rand(1024)
        results = chroma_client.query(
            collection_name=test_name,
            query_embeddings=[query_emb],
            n_results=2
        )
        
        assert 'ids' in results
        assert len(results['ids'][0]) == 2
        
        # Cleanup
        chroma_client.delete_collection(test_name)


class TestCollectionManager:
    """Test collection manager."""
    
    def test_get_collection_name(self):
        """Test collection naming."""
        org_id = "test-org-123"
        name = collection_manager.get_collection_name(org_id)
        
        assert "ekos" in name
        assert "test_org_123" in name
    
    def test_create_organization_collection(self):
        """Test organization collection creation."""
        org_id = "test-org-xyz"
        
        # Clean up
        try:
            collection_manager.delete_organization_collection(org_id)
        except:
            pass
        
        # Create
        collection = collection_manager.create_organization_collection(org_id)
        assert collection is not None
        
        # Verify
        stats = collection_manager.get_collection_stats(org_id)
        assert stats['exists'] is True
        
        # Cleanup
        collection_manager.delete_organization_collection(org_id)
    
    def test_organization_isolation(self):
        """Test organization isolation."""
        org1 = "test-org-001"
        org2 = "test-org-002"
        
        name1 = collection_manager.get_collection_name(org1)
        name2 = collection_manager.get_collection_name(org2)
        
        assert name1 != name2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
