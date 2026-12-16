"""One-off smoke-test seed script for Phase 3 verification. Not part of the app; delete after use."""
import uuid
from datetime import datetime

from models import get_db, Document, DocumentChunk, DocumentType, ProcessingStatus, SecurityClassification
from ingestion.embeddings import embedding_service
from ingestion.vectordb import vector_crud

ORG_ID = "f9329fd8-c292-4eb8-bf03-9d29a5612480"
USER_ID = "dd916690-46f7-4631-a35d-ee7084bb2566"

db = next(get_db())

doc = Document(
    id=str(uuid.uuid4()),
    organization_id=ORG_ID,
    uploaded_by=USER_ID,
    filename="hr_pto_policy.pdf",
    original_filename="HR PTO Policy.pdf",
    file_path="/tmp/hr_pto_policy.pdf",
    file_size=1024,
    mime_type="application/pdf",
    file_hash="testhash123",
    document_type=DocumentType.PDF,
    title="HR PTO Policy",
    author="Jane Smith",
    department="HR",
    language="en",
    topics=["policy", "pto", "benefits"],
    security_classification=SecurityClassification.INTERNAL,
    processing_status=ProcessingStatus.COMPLETED,
    embedding_model="BAAI/bge-large-en-v1.5",
    embedding_dimension=1024,
    total_chunks=2,
    embedded_chunks=2,
)
db.add(doc)
db.commit()

chunk_texts = [
    "Employees accrue paid time off (PTO) at a rate of 1.5 days per month, up to a maximum of 18 days per year. "
    "Unused PTO can be carried over into the next year, up to a cap of 5 days.",
    "To request time off, employees must submit a PTO request through the HR portal at least 5 business days "
    "in advance. Manager approval is required before the leave is confirmed.",
]

chunks = []
for i, text in enumerate(chunk_texts):
    chunk = DocumentChunk(
        id=str(uuid.uuid4()),
        document_id=doc.id,
        chunk_text=text,
        chunk_index=i,
        chunk_hash=f"hash{i}",
        page_number=1,
        section="Leave Policy",
        heading="PTO Accrual" if i == 0 else "Requesting Time Off",
        token_count=len(text.split()),
        character_count=len(text),
        language="en",
        embedded=True,
        embedding_model="BAAI/bge-large-en-v1.5",
    )
    db.add(chunk)
    chunks.append(chunk)

db.commit()

embeddings = embedding_service.generate_embeddings([c.chunk_text for c in chunks], use_cache=True, normalize=True)

vector_crud.add_chunk_embeddings(
    db=db,
    document_id=doc.id,
    organization_id=ORG_ID,
    chunks=chunks,
    embeddings=embeddings,
    model="BAAI/bge-large-en-v1.5",
    dimension=1024,
    document=doc,
)

print("SEEDED document_id:", doc.id)
print("SEEDED organization_id:", ORG_ID)
