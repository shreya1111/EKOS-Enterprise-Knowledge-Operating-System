"""Storage service for document files."""
import io
import os
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO, Optional, Union
import uuid
from datetime import datetime

from utils import settings, logger, ensure_directory, get_file_extension


class StorageBackend(ABC):
    """Abstract storage backend."""
    
    @abstractmethod
    async def save_file(self, file_data: BinaryIO, filename: str, organization_id: str) -> str:
        """Save file and return storage path."""
        pass
    
    @abstractmethod
    async def get_file(self, file_path: str) -> BinaryIO:
        """Retrieve file from storage."""
        pass
    
    @abstractmethod
    async def delete_file(self, file_path: str) -> bool:
        """Delete file from storage."""
        pass
    
    @abstractmethod
    async def file_exists(self, file_path: str) -> bool:
        """Check if file exists."""
        pass


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage."""
    
    def __init__(self, base_path: str):
        self.base_path = Path(base_path).expanduser()
        if not self.base_path.is_absolute():
            self.base_path = (Path.cwd() / self.base_path).resolve()
        ensure_directory(str(self.base_path))
    
    def _get_storage_path(self, organization_id: str, filename: str) -> Path:
        """Generate storage path for file."""
        # Organize by organization and date
        date_path = datetime.utcnow().strftime("%Y/%m/%d")
        org_path = self.base_path / organization_id / date_path
        ensure_directory(str(org_path))
        
        # Generate unique filename
        ext = get_file_extension(filename)
        unique_filename = f"{uuid.uuid4()}.{ext}" if ext else str(uuid.uuid4())
        
        return org_path / unique_filename
    
    async def save_file(self, file_data: Union[bytes, BinaryIO], filename: str, organization_id: str) -> str:
        """Save file to local storage."""
        storage_path = self._get_storage_path(organization_id, filename)
        
        try:
            if isinstance(file_data, (bytes, bytearray)):
                payload = io.BytesIO(file_data)
            else:
                payload = file_data

            with open(storage_path, 'wb') as f:
                shutil.copyfileobj(payload, f)
            
            # Return relative path from base
            return str(storage_path.relative_to(self.base_path))
        except Exception as e:
            logger.error("Failed to save file", error=str(e), filename=filename)
            raise
    
    async def get_file(self, file_path: str) -> BinaryIO:
        """Get file from local storage."""
        full_path = self.base_path / file_path
        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        return open(full_path, 'rb')
    
    async def delete_file(self, file_path: str) -> bool:
        """Delete file from local storage."""
        try:
            full_path = self.base_path / file_path
            if full_path.exists():
                full_path.unlink()
                return True
            return False
        except Exception as e:
            logger.error("Failed to delete file", error=str(e), file_path=file_path)
            return False
    
    async def file_exists(self, file_path: str) -> bool:
        """Check if file exists."""
        full_path = self.base_path / file_path
        return full_path.exists()
    
    def get_full_path(self, file_path: str) -> str:
        """Get full filesystem path."""
        if not file_path:
            return str(self.base_path)
        if os.path.isabs(file_path):
            return str(Path(file_path))
        return str((self.base_path / file_path).resolve())


class S3StorageBackend(StorageBackend):
    """S3-compatible storage (AWS S3, MinIO, etc)."""
    
    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str, region: str):
        import boto3
        
        self.bucket = bucket
        self.s3_client = boto3.client(
            's3',
            endpoint_url=endpoint if endpoint else None,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region
        )
        
        # Ensure bucket exists
        try:
            self.s3_client.head_bucket(Bucket=bucket)
        except:
            self.s3_client.create_bucket(Bucket=bucket)
    
    def _get_object_key(self, organization_id: str, filename: str) -> str:
        """Generate S3 object key."""
        date_path = datetime.utcnow().strftime("%Y/%m/%d")
        ext = get_file_extension(filename)
        unique_filename = f"{uuid.uuid4()}.{ext}" if ext else str(uuid.uuid4())
        
        return f"{organization_id}/{date_path}/{unique_filename}"
    
    async def save_file(self, file_data: BinaryIO, filename: str, organization_id: str) -> str:
        """Upload file to S3."""
        object_key = self._get_object_key(organization_id, filename)
        
        try:
            self.s3_client.upload_fileobj(file_data, self.bucket, object_key)
            return object_key
        except Exception as e:
            logger.error("Failed to upload to S3", error=str(e), filename=filename)
            raise
    
    async def get_file(self, file_path: str) -> BinaryIO:
        """Download file from S3."""
        import io
        
        try:
            response = self.s3_client.get_object(Bucket=self.bucket, Key=file_path)
            return io.BytesIO(response['Body'].read())
        except Exception as e:
            logger.error("Failed to download from S3", error=str(e), file_path=file_path)
            raise FileNotFoundError(f"File not found: {file_path}")
    
    async def delete_file(self, file_path: str) -> bool:
        """Delete file from S3."""
        try:
            self.s3_client.delete_object(Bucket=self.bucket, Key=file_path)
            return True
        except Exception as e:
            logger.error("Failed to delete from S3", error=str(e), file_path=file_path)
            return False
    
    async def file_exists(self, file_path: str) -> bool:
        """Check if file exists in S3."""
        try:
            self.s3_client.head_object(Bucket=self.bucket, Key=file_path)
            return True
        except:
            return False


class StorageService:
    """Main storage service."""
    
    def __init__(self):
        self.backend = self._initialize_backend()
    
    def _initialize_backend(self) -> StorageBackend:
        """Initialize storage backend based on configuration."""
        if settings.storage_type == "local":
            return LocalStorageBackend(settings.storage_path)
        elif settings.storage_type in ["s3", "minio"]:
            return S3StorageBackend(
                endpoint=settings.s3_endpoint,
                access_key=settings.s3_access_key,
                secret_key=settings.s3_secret_key,
                bucket=settings.s3_bucket,
                region=settings.s3_region
            )
        else:
            raise ValueError(f"Unsupported storage type: {settings.storage_type}")
    
    async def save_document(self, file_data: BinaryIO, filename: str, organization_id: str) -> str:
        """Save document file."""
        return await self.backend.save_file(file_data, filename, organization_id)
    
    async def get_document(self, file_path: str) -> BinaryIO:
        """Get document file."""
        return await self.backend.get_file(file_path)
    
    async def delete_document(self, file_path: str) -> bool:
        """Delete document file."""
        return await self.backend.delete_file(file_path)
    
    async def document_exists(self, file_path: str) -> bool:
        """Check if document exists."""
        return await self.backend.file_exists(file_path)
    
    def get_full_path(self, file_path: str) -> Optional[str]:
        """Get full filesystem path (for local storage only)."""
        if isinstance(self.backend, LocalStorageBackend):
            return self.backend.get_full_path(file_path)
        return None


# Global storage service instance
storage_service = StorageService()
