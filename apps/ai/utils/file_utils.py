"""File utility functions."""
import hashlib
import mimetypes
import os
from pathlib import Path
from typing import Optional, Tuple
from .config import settings


def get_file_hash(file_path: str) -> str:
    """Calculate SHA-256 hash of a file."""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def get_file_extension(filename: str) -> str:
    """Get file extension without dot."""
    return Path(filename).suffix.lstrip('.').lower()


def get_mime_type(filename: str) -> str:
    """Get MIME type from filename."""
    mime_type, _ = mimetypes.guess_type(filename)
    return mime_type or "application/octet-stream"


def is_allowed_extension(filename: str) -> bool:
    """Check if file extension is allowed."""
    ext = get_file_extension(filename)
    return ext in settings.allowed_extensions_list


def get_document_type(filename: str, mime_type: str) -> str:
    """Determine document type from filename and MIME type."""
    ext = get_file_extension(filename)
    
    if ext == 'pdf':
        return 'pdf'
    elif ext in ['docx', 'doc']:
        return 'docx' if ext == 'docx' else 'doc'
    elif ext == 'txt':
        return 'txt'
    elif ext in ['md', 'markdown']:
        return 'markdown'
    elif ext == 'csv':
        return 'csv'
    elif ext in ['xlsx', 'xls']:
        return 'xlsx' if ext == 'xlsx' else 'xls'
    elif ext in ['pptx', 'ppt']:
        return 'pptx' if ext == 'pptx' else 'ppt'
    elif ext in ['png', 'jpg', 'jpeg', 'gif', 'tiff', 'bmp']:
        return 'image'
    else:
        return 'other'


def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe storage."""
    # Remove path components
    filename = os.path.basename(filename)
    
    # Replace unsafe characters
    unsafe_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']
    for char in unsafe_chars:
        filename = filename.replace(char, '_')
    
    # Limit length
    name, ext = os.path.splitext(filename)
    if len(name) > 200:
        name = name[:200]
    
    return f"{name}{ext}"


def format_file_size(size_bytes: int) -> str:
    """Format file size in human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"


def ensure_directory(path: str) -> None:
    """Ensure directory exists."""
    Path(path).mkdir(parents=True, exist_ok=True)
