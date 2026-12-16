"""Vector CRUD operations for document chunks."""
from typing import List, Dict, Optional
import uuid
import numpy as np
from sqlalchemy.orm import Session
from models import DocumentChunk, Embedding
from ingestion.vectordb.chroma_client import chroma_client
from ingestion.vectordb.collection_manager import collection_manager
from utils import logger


class VectorCRUD:
    """
    CRUD operations for vector storage.
    
    Coordinates between:
    - PostgreSQL (DocumentChunk, Embedding tables)
    - ChromaDB (vector storage)
    """
    
    def __init__(self):
        """Initialize vector CRUD."""
        logger.info("Vector CRUD initialized")
    
    def add_chunk_embeddings(
        self,
        db: Session,
        document_id: str,
        organization_id: str,
        chunks: List[DocumentChunk],
        embeddings: List[np.ndarray],
        model: str,
        dimension: int,
        document: Optional["Document"] = None
    ) -> List[Embedding]:
        """
        Add chunk embeddings to vector database and PostgreSQL.
        
        Args:
            db: Database session
            document_id: Document ID
            organization_id: Organization ID
            chunks: List of DocumentChunk ORM objects
            embeddings: List of embedding vectors
            model: Embedding model name
            dimension: Embedding dimension
            document: Optional parent Document ORM object. When provided, its
                enterprise metadata (department, author, document_type,
                security_classification, topics/tags) is propagated onto each
                chunk's vector metadata so Phase 3 hybrid search can filter at
                the vector-store level instead of relying solely on a
                post-retrieval Postgres join (required for scaling to millions
                of chunks). Falls back to a DB lookup if not provided.
            
        Returns:
            List of Embedding records
        """
        if len(chunks) != len(embeddings):
            raise ValueError(f"Chunk count ({len(chunks)}) != embedding count ({len(embeddings)})")
        
        # Ensure collection exists
        collection = collection_manager.ensure_collection_exists(organization_id)
        collection_name = collection_manager.get_collection_name(organization_id)

        if document is None:
            from models import Document as DocumentModel
            document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
        
        # Prepare data for ChromaDB
        vector_ids = []
        chunk_texts = []
        metadatas = []
        embedding_records = []
        
        for chunk, embedding in zip(chunks, embeddings):
            # Generate vector ID
            vector_id = f"{document_id}_{chunk.chunk_index}"
            vector_ids.append(vector_id)
            chunk_texts.append(chunk.chunk_text)
            
            # Prepare metadata
            metadata = {
                'document_id': document_id,
                'chunk_id': chunk.id,
                'chunk_index': chunk.chunk_index,
                'organization_id': organization_id,
                'page_number': chunk.page_number if chunk.page_number else 0,
                'section': chunk.section or '',
                'heading': chunk.heading or '',
                'parent_heading': chunk.parent_heading or '',
                'token_count': chunk.token_count,
                'language': chunk.language or 'en'
            }

            # Phase 3: propagate enterprise metadata for filterable search
            if document is not None:
                metadata['department'] = document.department or ''
                metadata['author'] = document.author or ''
                metadata['document_type'] = document.document_type.value if document.document_type else ''
                metadata['security_classification'] = (
                    document.security_classification.value if document.security_classification else ''
                )
                metadata['tags'] = ','.join(document.topics) if document.topics else ''

            metadatas.append(metadata)
            
            # Create Embedding record
            embedding_record = Embedding(
                id=str(uuid.uuid4()),
                chunk_id=chunk.id,
                document_id=document_id,
                organization_id=organization_id,
                model=model,
                dimension=dimension,
                vector_id=vector_id
            )
            embedding_records.append(embedding_record)
            
            # Update chunk
            chunk.embedding_id = embedding_record.id
            chunk.embedded = True
            chunk.embedding_model = model
        
        # Add to ChromaDB
        try:
            chroma_client.add_embeddings(
                collection_name=collection_name,
                ids=vector_ids,
                embeddings=embeddings,
                documents=chunk_texts,
                metadatas=metadatas
            )
            
            logger.info("Embeddings added to ChromaDB",
                       organization_id=organization_id,
                       document_id=document_id,
                       count=len(embeddings))
        
        except Exception as e:
            logger.error("Failed to add embeddings to ChromaDB",
                        organization_id=organization_id,
                        document_id=document_id,
                        error=str(e))
            raise
        
        # Add to PostgreSQL
        try:
            for embedding_record in embedding_records:
                db.add(embedding_record)
            
            db.commit()
            
            logger.info("Embedding records saved to PostgreSQL",
                       document_id=document_id,
                       count=len(embedding_records))
        
        except Exception as e:
            logger.error("Failed to save embedding records",
                        document_id=document_id,
                        error=str(e))
            db.rollback()
            raise
        
        return embedding_records
    
    def delete_document_embeddings(
        self,
        db: Session,
        document_id: str,
        organization_id: str
    ):
        """
        Delete all embeddings for a document.
        
        Args:
            db: Database session
            document_id: Document ID
            organization_id: Organization ID
        """
        # Get all embeddings for document
        embeddings = db.query(Embedding).filter(
            Embedding.document_id == document_id,
            Embedding.organization_id == organization_id
        ).all()
        
        if not embeddings:
            logger.info("No embeddings found for document", document_id=document_id)
            return
        
        # Extract vector IDs
        vector_ids = [emb.vector_id for emb in embeddings]
        
        # Delete from ChromaDB
        collection_name = collection_manager.get_collection_name(organization_id)
        
        try:
            chroma_client.delete_embeddings(
                collection_name=collection_name,
                ids=vector_ids
            )
            
            logger.info("Embeddings deleted from ChromaDB",
                       document_id=document_id,
                       count=len(vector_ids))
        
        except Exception as e:
            logger.error("Failed to delete embeddings from ChromaDB",
                        document_id=document_id,
                        error=str(e))
        
        # Delete from PostgreSQL
        try:
            db.query(Embedding).filter(
                Embedding.document_id == document_id,
                Embedding.organization_id == organization_id
            ).delete()
            
            db.commit()
            
            logger.info("Embedding records deleted from PostgreSQL",
                       document_id=document_id)
        
        except Exception as e:
            logger.error("Failed to delete embedding records",
                        document_id=document_id,
                        error=str(e))
            db.rollback()
            raise
    
    def query_similar_chunks(
        self,
        organization_id: str,
        query_embedding: np.ndarray,
        n_results: int = 10,
        document_id: Optional[str] = None,
        metadata_filter: Optional[Dict] = None
    ) -> Dict:
        """
        Query for similar chunks.
        
        Args:
            organization_id: Organization ID
            query_embedding: Query embedding vector
            n_results: Number of results
            document_id: Filter by document ID (optional)
            metadata_filter: Additional metadata filters
            
        Returns:
            Query results
        """
        collection_name = collection_manager.get_collection_name(organization_id)
        
        # Build where clause
        where = metadata_filter or {}
        
        if document_id:
            where['document_id'] = document_id
        
        # Ensure organization filter
        where['organization_id'] = organization_id
        
        try:
            results = chroma_client.query(
                collection_name=collection_name,
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=where if where else None
            )
            
            logger.info("Similarity query completed",
                       organization_id=organization_id,
                       results_count=len(results.get('ids', [[]])[0]))
            
            return results
        
        except Exception as e:
            logger.error("Failed to query similar chunks",
                        organization_id=organization_id,
                        error=str(e))
            raise
    
    def get_document_embedding_stats(
        self,
        db: Session,
        document_id: str,
        organization_id: str
    ) -> Dict:
        """
        Get embedding statistics for a document.
        
        Args:
            db: Database session
            document_id: Document ID
            organization_id: Organization ID
            
        Returns:
            Statistics dictionary
        """
        # Count embeddings in PostgreSQL
        embedding_count = db.query(Embedding).filter(
            Embedding.document_id == document_id,
            Embedding.organization_id == organization_id
        ).count()
        
        # Count chunks
        chunk_count = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).count()
        
        # Count embedded chunks
        embedded_chunk_count = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id,
            DocumentChunk.embedded == True
        ).count()
        
        return {
            'document_id': document_id,
            'total_chunks': chunk_count,
            'embedded_chunks': embedded_chunk_count,
            'embedding_records': embedding_count,
            'completion_rate': (embedded_chunk_count / chunk_count * 100) if chunk_count > 0 else 0
        }


# Global instance
vector_crud = VectorCRUD()
