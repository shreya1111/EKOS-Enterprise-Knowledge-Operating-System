"""ChromaDB client for vector storage."""
import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.utils import embedding_functions
from typing import List, Dict, Optional
import numpy as np
from utils import logger, settings


class ChromaClient:
    """
    ChromaDB client for vector storage and similarity search.
    
    Features:
    - Collection management
    - Vector CRUD operations
    - Metadata indexing
    - Similarity search
    - Organization isolation
    """
    
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        persist_directory: Optional[str] = None
    ):
        """
        Initialize ChromaDB client.
        
        Args:
            host: ChromaDB host (default from settings)
            port: ChromaDB port (default from settings)
            persist_directory: Persistence directory (default from settings)
        """
        self.host = host or settings.chroma_host
        self.port = port or settings.chroma_port
        self.persist_directory = persist_directory or settings.chroma_persist_directory
        
        # Initialize client
        try:
            # Try HTTP client first (for remote ChromaDB)
            if self.host != "localhost" or self.port != 8001:
                logger.info("Connecting to ChromaDB server",
                           host=self.host,
                           port=self.port)
                
                self.client = chromadb.HttpClient(
                    host=self.host,
                    port=self.port,
                    headers={"Authorization": f"Bearer {settings.chroma_auth_token}"} if settings.chroma_auth_token else None,
                    settings=ChromaSettings(anonymized_telemetry=False),
                )
            else:
                # Use persistent client for local storage
                logger.info("Using persistent ChromaDB",
                           persist_directory=self.persist_directory)
                
                chroma_settings = ChromaSettings(
                    persist_directory=self.persist_directory,
                    anonymized_telemetry=False
                )
                
                self.client = chromadb.PersistentClient(
                    path=self.persist_directory,
                    settings=chroma_settings
                )
            
            # Test connection
            self.client.heartbeat()
            
            logger.info("ChromaDB client initialized successfully")
        
        except Exception as e:
            logger.error("Failed to initialize ChromaDB client", error=str(e))
            raise
    
    def create_collection(
        self,
        name: str,
        metadata: Optional[Dict] = None,
        get_or_create: bool = True
    ):
        """
        Create a new collection.
        
        Args:
            name: Collection name
            metadata: Collection metadata
            get_or_create: Return existing collection if exists
            
        Returns:
            ChromaDB collection
        """
        try:
            # Ensure metadata is not empty (ChromaDB requirement)
            collection_metadata = metadata if metadata else {'created_by': 'ekos'}
            
            if get_or_create:
                collection = self.client.get_or_create_collection(
                    name=name,
                    metadata=collection_metadata
                )
                logger.info("Collection retrieved/created", name=name)
            else:
                collection = self.client.create_collection(
                    name=name,
                    metadata=collection_metadata
                )
                logger.info("Collection created", name=name)
            
            return collection
        
        except Exception as e:
            logger.error("Failed to create collection", name=name, error=str(e))
            raise
    
    def get_collection(self, name: str):
        """
        Get existing collection.
        
        Args:
            name: Collection name
            
        Returns:
            ChromaDB collection or None
        """
        try:
            collection = self.client.get_collection(name=name)
            return collection
        
        except Exception as e:
            logger.warning("Collection not found", name=name)
            return None
    
    def delete_collection(self, name: str):
        """
        Delete collection.
        
        Args:
            name: Collection name
        """
        try:
            self.client.delete_collection(name=name)
            logger.info("Collection deleted", name=name)
        
        except Exception as e:
            logger.error("Failed to delete collection", name=name, error=str(e))
            raise
    
    def list_collections(self) -> List[str]:
        """
        List all collection names.
        
        Returns:
            List of collection names
        """
        try:
            collections = self.client.list_collections()
            names = [c.name for c in collections]
            return names
        
        except Exception as e:
            logger.error("Failed to list collections", error=str(e))
            return []
    
    def add_embeddings(
        self,
        collection_name: str,
        ids: List[str],
        embeddings: List[np.ndarray],
        documents: List[str],
        metadatas: Optional[List[Dict]] = None
    ):
        """
        Add embeddings to collection.
        
        Args:
            collection_name: Collection name
            ids: List of unique IDs
            embeddings: List of embedding vectors
            documents: List of document texts
            metadatas: List of metadata dictionaries
        """
        collection = self.get_collection(collection_name)
        if not collection:
            collection = self.create_collection(collection_name)
        
        try:
            # Convert numpy arrays to lists
            embeddings_list = [emb.tolist() if isinstance(emb, np.ndarray) else emb for emb in embeddings]
            
            collection.add(
                ids=ids,
                embeddings=embeddings_list,
                documents=documents,
                metadatas=metadatas or [{}] * len(ids)
            )
            
            logger.info("Embeddings added to collection",
                       collection=collection_name,
                       count=len(ids))
        
        except Exception as e:
            logger.error("Failed to add embeddings",
                        collection=collection_name,
                        error=str(e))
            raise
    
    def update_embeddings(
        self,
        collection_name: str,
        ids: List[str],
        embeddings: Optional[List[np.ndarray]] = None,
        documents: Optional[List[str]] = None,
        metadatas: Optional[List[Dict]] = None
    ):
        """
        Update existing embeddings.
        
        Args:
            collection_name: Collection name
            ids: List of IDs to update
            embeddings: Updated embeddings (optional)
            documents: Updated documents (optional)
            metadatas: Updated metadata (optional)
        """
        collection = self.get_collection(collection_name)
        if not collection:
            raise ValueError(f"Collection not found: {collection_name}")
        
        try:
            update_data = {'ids': ids}
            
            if embeddings:
                update_data['embeddings'] = [
                    emb.tolist() if isinstance(emb, np.ndarray) else emb 
                    for emb in embeddings
                ]
            
            if documents:
                update_data['documents'] = documents
            
            if metadatas:
                update_data['metadatas'] = metadatas
            
            collection.update(**update_data)
            
            logger.info("Embeddings updated",
                       collection=collection_name,
                       count=len(ids))
        
        except Exception as e:
            logger.error("Failed to update embeddings",
                        collection=collection_name,
                        error=str(e))
            raise
    
    def delete_embeddings(
        self,
        collection_name: str,
        ids: List[str]
    ):
        """
        Delete embeddings by IDs.
        
        Args:
            collection_name: Collection name
            ids: List of IDs to delete
        """
        collection = self.get_collection(collection_name)
        if not collection:
            logger.warning("Collection not found for deletion", name=collection_name)
            return
        
        try:
            collection.delete(ids=ids)
            
            logger.info("Embeddings deleted",
                       collection=collection_name,
                       count=len(ids))
        
        except Exception as e:
            logger.error("Failed to delete embeddings",
                        collection=collection_name,
                        error=str(e))
            raise
    
    def query(
        self,
        collection_name: str,
        query_embeddings: List[np.ndarray],
        n_results: int = 10,
        where: Optional[Dict] = None,
        where_document: Optional[Dict] = None
    ) -> Dict:
        """
        Query collection for similar embeddings.
        
        Args:
            collection_name: Collection name
            query_embeddings: Query embedding vectors
            n_results: Number of results to return
            where: Metadata filters
            where_document: Document content filters
            
        Returns:
            Query results
        """
        collection = self.get_collection(collection_name)
        if not collection:
            raise ValueError(f"Collection not found: {collection_name}")
        
        try:
            # Convert numpy arrays to lists
            query_list = [
                emb.tolist() if isinstance(emb, np.ndarray) else emb 
                for emb in query_embeddings
            ]
            
            results = collection.query(
                query_embeddings=query_list,
                n_results=n_results,
                where=where,
                where_document=where_document
            )
            
            return results
        
        except Exception as e:
            logger.error("Failed to query collection",
                        collection=collection_name,
                        error=str(e))
            raise
    
    def get_collection_stats(self, collection_name: str) -> Dict:
        """
        Get collection statistics.
        
        Args:
            collection_name: Collection name
            
        Returns:
            Dictionary with collection stats
        """
        collection = self.get_collection(collection_name)
        if not collection:
            return {'exists': False}
        
        try:
            count = collection.count()
            
            return {
                'exists': True,
                'name': collection_name,
                'count': count,
                'metadata': collection.metadata
            }
        
        except Exception as e:
            logger.error("Failed to get collection stats",
                        collection=collection_name,
                        error=str(e))
            return {'exists': True, 'error': str(e)}
    
    def reset(self):
        """Reset ChromaDB (delete all collections)."""
        try:
            self.client.reset()
            logger.info("ChromaDB reset")
        
        except Exception as e:
            logger.error("Failed to reset ChromaDB", error=str(e))
            raise


# Global instance
chroma_client = ChromaClient()
