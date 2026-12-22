"""Builds ChromaDB `where` clauses and SQLAlchemy filters from MetadataFilters."""
from typing import Dict, Optional, List, Any

from rag.models import MetadataFilters
from utils import logger


class MetadataFilterBuilder:
    """Translates enterprise metadata filters into backend-specific filter clauses."""

    def build_chroma_where(
        self,
        organization_id: str,
        filters: Optional[MetadataFilters] = None,
        document_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Build a ChromaDB `where` clause.

        ChromaDB's `where` supports equality and `$in`/`$and`/`$or` operators.
        Note: chunk-level vector metadata currently stores organization_id,
        document_id, page_number, section, heading, parent_heading, token_count,
        language, chunk_index (see ingestion/vectordb/vector_crud.py). Fields such
        as department/author/security_classification live on the Document row in
        Postgres, not (yet) on the vector metadata -- so those filters are applied
        as a post-retrieval join/filter step (see HybridSearchEngine) rather than
        pushed into Chroma's `where`, unless already present in vector metadata.
        """
        clauses: List[Dict[str, Any]] = [{"organization_id": {"$eq": organization_id}}]

        if document_id:
            clauses.append({"document_id": {"$eq": document_id}})

        if filters:
            if filters.document_id:
                clauses.append({"document_id": {"$eq": filters.document_id}})

            if filters.document_ids:
                clauses.append({"document_id": {"$in": filters.document_ids}})

            if filters.language:
                clauses.append({"language": {"$eq": filters.language}})

        if len(clauses) == 1:
            return clauses[0]

        return {"$and": clauses}

    def matches_document_filters(
        self,
        filters: Optional[MetadataFilters],
        document_department: Optional[str],
        document_author: Optional[str],
        document_type: Optional[str],
        security_classification: Optional[str],
        document_tags: Optional[List[str]],
        document_created_at=None,
    ) -> bool:
        """
        Post-retrieval filter applied against the parent Document's metadata
        fields that are not present in vector store metadata (department,
        author, document_type, security_classification, tags, date range).
        """
        if not filters:
            return True

        if filters.department and document_department not in filters.department:
            return False

        if filters.author and document_author not in filters.author:
            return False

        if filters.document_type and document_type not in filters.document_type:
            return False

        if filters.security_classification and security_classification not in filters.security_classification:
            return False

        if filters.tags:
            doc_tags = set(document_tags or [])
            if not doc_tags.intersection(set(filters.tags)):
                return False

        if filters.date_from and document_created_at and document_created_at < filters.date_from:
            return False

        if filters.date_to and document_created_at and document_created_at > filters.date_to:
            return False

        return True


# Global instance
metadata_filter_builder = MetadataFilterBuilder()
