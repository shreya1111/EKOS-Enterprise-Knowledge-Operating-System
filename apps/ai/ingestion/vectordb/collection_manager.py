"""Collection manager for organizing embeddings by organization."""
from typing import List, Dict, Optional
from ingestion.vectordb.chroma_client import chroma_client
from utils import logger


class CollectionManager:
    """
    Manages ChromaDB collections for multi-tenant organization isolation.
    
    Features:
    - Organization-specific collections
    - Collection naming conventions
    - Metadata management
    - Collection lifecycle
    """
    
    def __init__(self):
        """Initialize collection manager."""
        self.collection_prefix = "ekos"
        logger.info("Collection manager initialized")
    
    def get_collection_name(self, organization_id: str) -> str:
        """
        Get collection name for organization.
        
        Args:
            organization_id: Organization ID
            
        Returns:
            Collection name
        """
        # ChromaDB collection names must be alphanumeric with underscores/hyphens
        # Replace any invalid characters
        safe_org_id = organization_id.replace('-', '_')
        return f"{self.collection_prefix}_{safe_org_id}"
    
    def create_organization_collection(
        self,
        organization_id: str,
        metadata: Optional[Dict] = None
    ):
        """
        Create collection for organization.
        
        Args:
            organization_id: Organization ID
            metadata: Additional metadata
            
        Returns:
            ChromaDB collection
        """
        collection_name = self.get_collection_name(organization_id)
        
        collection_metadata = {
            'organization_id': organization_id,
            'type': 'document_embeddings',
            'version': '1.0'
        }
        
        if metadata:
            collection_metadata.update(metadata)
        
        collection = chroma_client.create_collection(
            name=collection_name,
            metadata=collection_metadata,
            get_or_create=True
        )
        
        logger.info("Organization collection created",
                   organization_id=organization_id,
                   collection_name=collection_name)
        
        return collection
    
    def get_organization_collection(self, organization_id: str):
        """
        Get collection for organization.
        
        Args:
            organization_id: Organization ID
            
        Returns:
            ChromaDB collection or None
        """
        collection_name = self.get_collection_name(organization_id)
        return chroma_client.get_collection(collection_name)
    
    def delete_organization_collection(self, organization_id: str):
        """
        Delete collection for organization.
        
        Args:
            organization_id: Organization ID
        """
        collection_name = self.get_collection_name(organization_id)
        chroma_client.delete_collection(collection_name)
        
        logger.info("Organization collection deleted",
                   organization_id=organization_id,
                   collection_name=collection_name)
    
    def list_organization_collections(self) -> List[Dict]:
        """
        List all organization collections.
        
        Returns:
            List of collection info dictionaries
        """
        all_collections = chroma_client.list_collections()
        
        org_collections = []
        
        for collection_name in all_collections:
            if collection_name.startswith(f"{self.collection_prefix}_"):
                stats = chroma_client.get_collection_stats(collection_name)
                
                # Extract organization_id from collection name
                org_id = collection_name.replace(f"{self.collection_prefix}_", "").replace('_', '-')
                
                org_collections.append({
                    'collection_name': collection_name,
                    'organization_id': org_id,
                    'count': stats.get('count', 0),
                    'metadata': stats.get('metadata', {})
                })
        
        return org_collections
    
    def get_collection_stats(self, organization_id: str) -> Dict:
        """
        Get statistics for organization collection.
        
        Args:
            organization_id: Organization ID
            
        Returns:
            Statistics dictionary
        """
        collection_name = self.get_collection_name(organization_id)
        return chroma_client.get_collection_stats(collection_name)
    
    def ensure_collection_exists(self, organization_id: str):
        """
        Ensure collection exists for organization (create if not exists).
        
        Args:
            organization_id: Organization ID
            
        Returns:
            ChromaDB collection
        """
        collection = self.get_organization_collection(organization_id)
        
        if collection is None:
            collection = self.create_organization_collection(organization_id)
        
        return collection


# Global instance
collection_manager = CollectionManager()
