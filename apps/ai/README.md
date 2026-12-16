# EKOS Document Intelligence - Phase 2

## Overview

Enterprise Document Intelligence Pipeline for transforming uploaded documents into structured, searchable, AI-ready knowledge.

## Architecture

```
Upload → Storage → OCR → Parsing → Metadata → Cleaning → Chunking → Embeddings → Vector DB → Indexed
```

## Tech Stack

- **Framework**: FastAPI (Python 3.10+)
- **Database**: PostgreSQL (shared with Node.js API)
- **Vector DB**: ChromaDB
- **Queue**: Celery + Redis
- **OCR**: PaddleOCR
- **Parsing**: Docling, PyMuPDF, python-docx, openpyxl, python-pptx
- **Embeddings**: BAAI/bge-large-en-v1.5 (Sentence Transformers)
- **Chunking**: LangChain Text Splitters
- **Storage**: Local / S3-compatible

## Folder Structure

```
apps/ai/
├── api/                    # FastAPI application
│   ├── routes/            # API endpoints
│   ├── dependencies.py    # FastAPI dependencies
│   └── main.py           # Application entry point
├── ingestion/             # Document ingestion pipeline
│   ├── parsers/          # Document parsers (PDF, DOCX, etc.)
│   ├── ocr/              # OCR processing
│   ├── preprocessing/    # Text cleaning & normalization
│   ├── chunking/         # Semantic chunking engine
│   ├── embeddings/       # Embedding generation
│   └── vectordb/         # ChromaDB integration
├── workers/               # Celery background workers
│   ├── document_processor.py
│   ├── ocr_worker.py
│   ├── embedding_worker.py
│   └── celery_app.py
├── storage/               # File storage abstraction
├── metadata/              # Metadata extraction
├── models/                # Database models & schemas
├── services/              # Business logic services
├── utils/                 # Utilities
└── tests/                 # Test suites
```

## Database Schema

### Core Tables

**ai_documents**: Main document registry
- Document metadata, file info, processing status
- References to original Node.js users & organizations
- Links to chunks and processing jobs

**ai_document_chunks**: Semantic chunks
- Chunked text with hierarchical metadata
- Page numbers, sections, headings
- Token counts, embedding status

**ai_embeddings**: Vector embeddings
- Links chunks to ChromaDB vectors
- Model version tracking
- Organization isolation

**ai_processing_jobs**: Background jobs
- Celery task tracking
- Progress monitoring
- Error handling

**ai_document_metadata**: Extended metadata
- Key-value flexible metadata
- Confidence scores
- Source tracking (OCR, parser, user)

**ai_audit_logs**: Document operations audit trail

## API Endpoints

### Document Upload
```
POST /api/v1/documents/upload
- Multipart file upload
- Organization context from JWT
- Returns document_id and job_id
- Triggers async processing pipeline
```

### Document Management
```
GET /api/v1/documents              # List documents (paginated)
GET /api/v1/documents/{id}         # Get document details
DELETE /api/v1/documents/{id}      # Delete document
POST /api/v1/documents/{id}/reprocess  # Reprocess document
```

### Processing Status
```
GET /api/v1/documents/{id}/status  # Get processing status
GET /api/v1/processing-jobs/{id}   # Get job details
```

### Chunks & Metadata
```
GET /api/v1/documents/{id}/chunks  # Get document chunks
GET /api/v1/documents/{id}/metadata # Get extracted metadata
```

## Document Processing Pipeline

### 1. Upload & Validation
- File type validation (MIME + extension)
- Size validation (configurable limit)
- Duplicate detection (SHA-256 hash)
- Virus scan interface (future)

### 2. Storage
- Local filesystem (development)
- S3-compatible storage (production)
- Organized by organization/date
- Immutable storage with versioning

### 3. OCR Processing (if needed)
- Automatic image/scan detection
- PaddleOCR for text extraction
- Table detection
- Layout analysis
- Confidence scoring

### 4. Document Parsing
- **PDF**: PyMuPDF + pdfplumber
- **DOCX**: python-docx
- **Excel**: openpyxl
- **PowerPoint**: python-pptx
- **Images**: Pillow + OCR
- **Text**: Direct parsing

Extract:
- Document structure (headings, sections)
- Tables (preserve structure)
- Images with captions
- Hyperlinks
- Metadata from document properties

### 5. Metadata Extraction
Automatic extraction of:
- Title, author, department
- Creation/modification dates
- Keywords and topics (NLP)
- Language detection
- Document classification
- Security classification inference

### 6. Text Preprocessing
- Unicode normalization
- Whitespace cleanup
- Remove OCR artifacts
- Remove headers/footers (repeated)
- Encoding fixes
- Special character handling

### 7. Semantic Chunking
- Structure-aware chunking
- Never split tables, lists, code blocks
- Maintain parent-child relationships
- Add contextual metadata to each chunk:
  - Document ID, chunk index
  - Page number, section, heading
  - Organization, department
  - Language, timestamps

### 8. Embedding Generation
- Model: BAAI/bge-large-en-v1.5 (1024 dims)
- Batch processing (configurable size)
- GPU acceleration (if available)
- Embedding cache for deduplication
- Retry mechanism with exponential backoff

### 9. Vector Storage
- ChromaDB for vector storage
- Organization-based collections
- Metadata filters for search
- Automatic indexing

### 10. Completion
- Update document status
- Calculate statistics (chunks, tokens)
- Trigger notifications (future)
- Audit logging

## Background Processing

### Celery Workers

**document_processor_worker**
- Orchestrates entire pipeline
- Handles retries and failures
- Progress tracking

**ocr_worker**
- Dedicated OCR processing
- Resource-intensive operations
- GPU queue support

**embedding_worker**
- Batch embedding generation
- GPU acceleration
- Model version management

### Celery Configuration
```python
# Task routing
CELERY_ROUTES = {
    'tasks.process_document': {'queue': 'documents'},
    'tasks.ocr_document': {'queue': 'ocr'},
    'tasks.generate_embeddings': {'queue': 'embeddings'},
}

# Retry policy
CELERY_TASK_MAX_RETRIES = 3
CELERY_TASK_DEFAULT_RETRY_DELAY = 60
```

## ChromaDB Integration

### Collections Structure
```
Organization-based collections:
- org_{organization_id}_documents

Metadata stored with each vector:
- document_id
- chunk_id
- page_number
- section
- heading
- organization_id
- department
- language
- created_at
```

### Query Interface
```python
# Future Phase 3 integration point
results = vector_db.search(
    query_embedding=embedding,
    organization_id=org_id,
    filters={"department": "engineering"},
    n_results=10
)
```

## Supported File Types

### Implemented
- ✅ PDF (native + scanned)
- ✅ DOCX
- ✅ TXT
- ✅ Markdown
- ✅ CSV
- ✅ Excel (XLSX, XLS)
- ✅ PowerPoint (PPTX, PPT)
- ✅ Images (PNG, JPG, JPEG, GIF, TIFF)

### Future Support
- 🔄 Audio (transcription)
- 🔄 Video (transcription + keyframe OCR)
- 🔄 ZIP archives (recursive processing)
- 🔄 HTML/Web pages

## Configuration

### Environment Variables
```env
# Database
DATABASE_URL=postgresql://ekos:password@localhost:5432/ekos

# Redis & Celery
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1

# Storage
STORAGE_TYPE=local  # or s3, minio
STORAGE_PATH=./storage/documents

# ChromaDB
CHROMA_PERSIST_DIRECTORY=./storage/chromadb

# Embeddings
EMBEDDING_MODEL=BAAI/bge-large-en-v1.5
EMBEDDING_DEVICE=cpu  # or cuda

# Processing
MAX_UPLOAD_SIZE=104857600  # 100MB
CHUNK_SIZE=512
CHUNK_OVERLAP=50

# OCR
OCR_ENABLED=true
OCR_LANGUAGE=en
```

## Running the Service

### Development
```bash
# Install dependencies
pip install -r requirements.txt

# Run database migrations
alembic upgrade head

# Start FastAPI server
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

# Start Celery worker
celery -A workers.celery_app worker --loglevel=info

# Start ChromaDB (if not using embedded mode)
chroma run --host 0.0.0.0 --port 8001
```

### Docker
```bash
docker-compose up -d ai-api ai-worker ai-chromadb
```

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test suite
pytest tests/test_parsers.py
pytest tests/test_embeddings.py
pytest tests/test_api.py
```

## Performance Considerations

### Optimization Strategies
1. **Batch Processing**: Group embedding generation
2. **Async I/O**: Non-blocking file operations
3. **Streaming Uploads**: Handle large files efficiently
4. **Pagination**: API responses with cursor-based pagination
5. **Caching**: Embedding cache, parsed document cache
6. **Parallel OCR**: Multi-threaded page processing
7. **Memory Management**: Stream processing for large docs

### Scalability
- Horizontal scaling of Celery workers
- Separate queues for CPU vs GPU tasks
- ChromaDB sharding (future)
- Object storage for files (S3)
- Read replicas for PostgreSQL

## Security

### Implementation
- ✅ File type validation (MIME + extension)
- ✅ Maximum upload size enforcement
- ✅ Organization isolation (all queries filtered)
- ✅ Secure file storage (organization-scoped)
- ✅ Audit logging (all operations tracked)
- ✅ JWT authentication (shared with Node.js API)
- 🔄 Virus scanning (interface ready)
- 🔄 Encryption at rest (S3)
- 🔄 Rate limiting (API gateway)

## Integration with Phase 1

### Shared Resources
- **Database**: PostgreSQL (same instance)
- **Redis**: Shared Redis instance (different DB numbers)
- **Authentication**: JWT tokens from Node.js API
- **Organizations**: References `organizations` table
- **Users**: References `users` table
- **Audit**: Shared audit logging

### API Gateway
```
nginx/API Gateway
├── /api/* → Node.js API (port 4000)
└── /api/v1/ai/* → Python AI API (port 8000)
```

## Future Integration Points (Phase 3)

### RAG (Retrieval-Augmented Generation)
```python
# Search interface ready
POST /api/v1/search
{
  "query": "What are our Q4 goals?",
  "organization_id": "...",
  "filters": {"department": "sales"},
  "n_results": 10
}

# Returns relevant chunks with metadata
```

### Enterprise Search
```python
# Full-text + semantic search
POST /api/v1/enterprise-search
{
  "query": "budget planning 2024",
  "search_type": "hybrid",  # semantic, full-text, hybrid
  "filters": {...}
}
```

### AI Agents
- Document summaries
- Q&A over documents
- Document comparison
- Insight extraction

### Knowledge Graphs
- Entity extraction from documents
- Relationship mapping
- Topic modeling
- Citation graphs

## Monitoring & Observability

### Metrics
- Documents processed per minute
- Average processing time per document type
- OCR accuracy rates
- Embedding generation speed
- Storage usage per organization
- Queue depths (Celery)
- Error rates by pipeline stage

### Logging
- Structured logging (structlog)
- Log levels by environment
- Request tracing
- Error tracking with stack traces

### Health Checks
```
GET /health
GET /health/db
GET /health/redis
GET /health/storage
GET /health/chromadb
```

## Error Handling

### Retry Strategy
- Automatic retry with exponential backoff
- Maximum retry attempts configurable
- Dead letter queue for failed jobs
- Manual reprocessing via API

### Error Types
- ❌ **Validation Errors**: Rejected immediately
- ❌ **Storage Errors**: Retry with backoff
- ❌ **OCR Failures**: Fall back to basic text extraction
- ❌ **Parsing Errors**: Mark document as partially processed
- ❌ **Embedding Failures**: Retry with model fallback

## Development Guidelines

### Code Style
- PEP 8 compliance
- Type hints (Python 3.10+)
- Docstrings (Google style)
- Async/await for I/O operations

### Testing Requirements
- Unit tests for all parsers
- Integration tests for pipelines
- API endpoint tests
- Mock external dependencies
- Minimum 80% coverage

### Git Workflow
- Feature branches from `main`
- PR reviews required
- CI/CD pipeline runs tests
- Semantic versioning

## Troubleshooting

### Common Issues

**1. ChromaDB Connection Failed**
```bash
# Check if ChromaDB is running
curl http://localhost:8001/api/v1/heartbeat

# Restart ChromaDB
chroma run --host 0.0.0.0 --port 8001
```

**2. Celery Worker Not Processing**
```bash
# Check worker status
celery -A workers.celery_app inspect active

# Restart worker
celery -A workers.celery_app worker --loglevel=debug
```

**3. OCR Not Working**
```bash
# Install PaddleOCR dependencies
pip install paddleocr paddlepaddle

# Test OCR
python -c "from paddleocr import PaddleOCR; ocr = PaddleOCR()"
```

**4. Out of Memory**
```bash
# Reduce batch size
export EMBEDDING_BATCH_SIZE=16

# Increase worker memory limit
celery worker --max-memory-per-child=500000
```

## License

MIT License - Part of EKOS Enterprise Knowledge Operating System

## Support

For issues and questions:
- GitHub Issues: [ekos/issues]
- Documentation: [docs.ekos.ai]
- Email: support@ekos.ai
