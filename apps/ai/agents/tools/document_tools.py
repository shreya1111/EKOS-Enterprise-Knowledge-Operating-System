"""Document lookup / preview tools, backed by existing Phase 1-2 models
(`models.Document`, `models.DocumentChunk`) -- no new document storage logic,
per the Phase 4 scope rules (no document ingestion/upload/OCR)."""
from sqlalchemy.orm import Session

from agents.tools.base import BaseTool
from agents.tools.registry import tool_registry
from models import Document, DocumentChunk


class DocumentLookupTool(BaseTool):
    """Fetch document metadata by id."""
    name = "document_lookup"
    description = "Look up an enterprise document's metadata (title, author, department, type) by its document id."

    async def _execute(self, organization_id: str, db: Session, document_id: str, **kwargs):
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None),
        ).first()

        if document is None:
            return None

        return {
            "id": document.id,
            "title": document.title,
            "filename": document.original_filename,
            "author": document.author,
            "department": document.department,
            "document_type": document.document_type.value if document.document_type else None,
            "security_classification": document.security_classification.value if document.security_classification else None,
        }

    def summarize(self, data) -> str:
        if data is None:
            return "Document not found"
        return f"Document: {data.get('title') or data.get('filename')}"


class DocumentPreviewTool(BaseTool):
    """Return the first N chunks of a document as a lightweight preview."""
    name = "document_preview"
    description = "Retrieve a short text preview (first few chunks) of a specific enterprise document."

    async def _execute(self, organization_id: str, db: Session, document_id: str, max_chunks: int = 3, **kwargs):
        document = db.query(Document).filter(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None),
        ).first()

        if document is None:
            return None

        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id,
        ).order_by(DocumentChunk.chunk_index.asc()).limit(max_chunks).all()

        return {
            "document_id": document_id,
            "title": document.title,
            "preview": "\n\n".join(c.chunk_text for c in chunks),
        }

    def summarize(self, data) -> str:
        if data is None:
            return "Document not found"
        return f"Preview of '{data.get('title') or data['document_id']}': {data['preview'][:150]}..."


tool_registry.register(DocumentLookupTool())
tool_registry.register(DocumentPreviewTool())
