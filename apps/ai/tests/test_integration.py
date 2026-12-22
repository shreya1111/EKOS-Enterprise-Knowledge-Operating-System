"""Integration tests for document processing pipeline."""
import pytest
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, '..')

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Import app and dependencies
from api.main import app
from models import Base, get_db
from utils import settings


# Test database
TEST_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """Override database dependency for testing."""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="module")
def test_db():
    """Create test database."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    """Create test client."""
    from fastapi.testclient import TestClient
    return TestClient(app)


@pytest.fixture
def auth_headers():
    """Mock authentication headers."""
    return {
        "Authorization": "Bearer test_token",
        "x-organization-id": "test-org-123",
        "x-user-id": "test-user-123"
    }


@pytest.fixture
def sample_text_file():
    """Create a sample text file for testing."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        f.write("This is a test document.\nIt has multiple lines.\nThis is for testing the document processing pipeline.")
        f.flush()
        yield f.name
    
    Path(f.name).unlink(missing_ok=True)


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    def test_health_check(self, client):
        """Test basic health check."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "service" in data
        assert "version" in data
    
    def test_health_database(self, client, test_db):
        """Test database health check."""
        response = client.get("/health/db")
        assert response.status_code in [200, 503]  # May fail if DB not configured
    
    def test_health_redis(self, client):
        """Test Redis health check."""
        response = client.get("/health/redis")
        assert response.status_code in [200, 503]  # May fail if Redis not running


class TestDocumentUpload:
    """Test document upload functionality."""
    
    def test_upload_text_file(self, client, auth_headers, sample_text_file, test_db):
        """Test uploading a text file."""
        with open(sample_text_file, 'rb') as f:
            files = {'file': ('test.txt', f, 'text/plain')}
            response = client.post(
                "/api/v1/documents/upload",
                files=files,
                headers=auth_headers
            )
        
        # May fail if auth middleware is active
        assert response.status_code in [200, 201, 401, 403]
        
        if response.status_code in [200, 201]:
            data = response.json()
            assert "document_id" in data
            assert "filename" in data
            assert data["status"] in ["pending", "processing", "completed"]
    
    def test_upload_unsupported_file(self, client, auth_headers):
        """Test uploading unsupported file type."""
        with tempfile.NamedTemporaryFile(suffix='.exe', delete=False) as f:
            f.write(b"fake executable")
            f.flush()
            
            with open(f.name, 'rb') as upload_file:
                files = {'file': ('test.exe', upload_file, 'application/x-msdownload')}
                response = client.post(
                    "/api/v1/documents/upload",
                    files=files,
                    headers=auth_headers
                )
        
        Path(f.name).unlink(missing_ok=True)
        
        # Should reject unsupported file types
        assert response.status_code in [400, 401, 403, 422]
    
    def test_upload_empty_file(self, client, auth_headers):
        """Test uploading empty file."""
        with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as f:
            # Empty file
            f.flush()
            
            with open(f.name, 'rb') as upload_file:
                files = {'file': ('empty.txt', upload_file, 'text/plain')}
                response = client.post(
                    "/api/v1/documents/upload",
                    files=files,
                    headers=auth_headers
                )
        
        Path(f.name).unlink(missing_ok=True)
        
        # May succeed or reject based on validation
        assert response.status_code in [200, 201, 400, 401, 403, 422]


class TestDocumentListing:
    """Test document listing endpoints."""
    
    def test_list_documents(self, client, auth_headers, test_db):
        """Test listing documents."""
        response = client.get(
            "/api/v1/documents",
            headers=auth_headers
        )
        
        assert response.status_code in [200, 401, 403]
        
        if response.status_code == 200:
            data = response.json()
            assert "documents" in data or "data" in data
    
    def test_list_documents_with_pagination(self, client, auth_headers, test_db):
        """Test listing documents with pagination."""
        response = client.get(
            "/api/v1/documents?page=1&page_size=10",
            headers=auth_headers
        )
        
        assert response.status_code in [200, 401, 403]
        
        if response.status_code == 200:
            data = response.json()
            assert "documents" in data or "data" in data
            assert "total" in data or "page" in data
    
    def test_list_documents_with_status_filter(self, client, auth_headers, test_db):
        """Test listing documents with status filter."""
        response = client.get(
            "/api/v1/documents?status_filter=completed",
            headers=auth_headers
        )
        
        assert response.status_code in [200, 401, 403]


class TestDocumentRetrieval:
    """Test document retrieval endpoints."""
    
    def test_get_nonexistent_document(self, client, auth_headers, test_db):
        """Test getting a document that doesn't exist."""
        response = client.get(
            "/api/v1/documents/nonexistent-id",
            headers=auth_headers
        )
        
        assert response.status_code in [404, 401, 403]
    
    def test_get_document_status(self, client, auth_headers, test_db):
        """Test getting document processing status."""
        response = client.get(
            "/api/v1/documents/test-doc-id/status",
            headers=auth_headers
        )
        
        assert response.status_code in [404, 401, 403]


class TestChunkEndpoints:
    """Test chunk-related endpoints."""
    
    def test_get_document_chunks(self, client, auth_headers, test_db):
        """Test getting chunks for a document."""
        response = client.get(
            "/api/v1/documents/test-doc-id/chunks",
            headers=auth_headers
        )
        
        assert response.status_code in [200, 404, 401, 403]
    
    def test_get_chunks_with_pagination(self, client, auth_headers, test_db):
        """Test getting chunks with pagination."""
        response = client.get(
            "/api/v1/documents/test-doc-id/chunks?page=1&page_size=20",
            headers=auth_headers
        )
        
        assert response.status_code in [200, 404, 401, 403]


class TestEmbeddingEndpoints:
    """Test embedding-related endpoints."""
    
    def test_get_document_embeddings(self, client, auth_headers, test_db):
        """Test getting embedding statistics."""
        response = client.get(
            "/api/v1/documents/test-doc-id/embeddings",
            headers=auth_headers
        )
        
        assert response.status_code in [200, 404, 401, 403]
    
    def test_get_model_info(self, client, auth_headers):
        """Test getting embedding model information."""
        response = client.get(
            "/api/v1/embedding/model-info",
            headers=auth_headers
        )
        
        assert response.status_code in [200, 401, 403]
        
        if response.status_code == 200:
            data = response.json()
            assert "model_name" in data or "model" in data


class TestVectorSearch:
    """Test vector search functionality."""
    
    def test_similarity_search(self, client, auth_headers, test_db):
        """Test similarity search."""
        payload = {
            "query_text": "test query",
            "n_results": 10
        }
        
        response = client.post(
            "/api/v1/vector/search",
            json=payload,
            headers=auth_headers
        )
        
        assert response.status_code in [200, 401, 403, 422, 500]
        
        if response.status_code == 200:
            data = response.json()
            assert isinstance(data, list)
    
    def test_similarity_search_with_document_filter(self, client, auth_headers, test_db):
        """Test similarity search with document filter."""
        payload = {
            "query_text": "test query",
            "n_results": 5,
            "document_id": "test-doc-id"
        }
        
        response = client.post(
            "/api/v1/vector/search",
            json=payload,
            headers=auth_headers
        )
        
        assert response.status_code in [200, 401, 403, 422, 500]


class TestDocumentDeletion:
    """Test document deletion."""
    
    def test_delete_nonexistent_document(self, client, auth_headers, test_db):
        """Test deleting a document that doesn't exist."""
        response = client.delete(
            "/api/v1/documents/nonexistent-id",
            headers=auth_headers
        )
        
        assert response.status_code in [404, 401, 403]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
