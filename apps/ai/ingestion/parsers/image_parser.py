"""Image parser using Pillow and OCR."""
from PIL import Image
from pathlib import Path
import time

from .base_parser import (
    BaseParser, ParsedDocument, DocumentPage, DocumentMetadata,
    DocumentImage
)
from utils import logger


class ImageParser(BaseParser):
    """Parser for image files."""
    
    def can_parse(self, file_path: str, mime_type: str) -> bool:
        """Check if file is an image."""
        ext = Path(file_path).suffix.lower()
        return (ext in ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.tiff', '.tif', '.webp'] or 
                mime_type.startswith('image/'))
    
    def parse(self, file_path: str) -> ParsedDocument:
        """Parse image document."""
        start_time = time.time()
        
        try:
            # Open image
            img = Image.open(file_path)
            
            # Get image info
            width, height = img.size
            format_name = img.format
            
            # Read image data
            import io
            img_bytes = io.BytesIO()
            img.save(img_bytes, format=format_name)
            img_data = img_bytes.getvalue()
            
            # Create image object
            doc_image = DocumentImage(
                page=1,
                image_data=img_data,
                format=format_name.lower() if format_name else 'unknown'
            )
            
            # Create page (no text yet - requires OCR)
            page = DocumentPage(
                page_number=1,
                text="",
                width=float(width),
                height=float(height),
                images=[doc_image]
            )
            
            # Extract basic metadata
            metadata = self._extract_image_metadata(img, file_path)
            metadata.page_count = 1
            
            img.close()
            
            processing_time = time.time() - start_time
            
            # Images require OCR for text extraction
            return ParsedDocument(
                pages=[page],
                text="",  # Empty until OCR
                sections=[],
                paragraphs=[],
                headings=[],
                tables=[],
                images=[doc_image],
                lists=[],
                links=[],
                metadata=metadata,
                requires_ocr=True,  # Image requires OCR
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"Image parsing failed", error=str(e), file=file_path)
            raise
    
    def _extract_image_metadata(self, img: Image.Image, file_path: str) -> DocumentMetadata:
        """Extract image metadata."""
        metadata = DocumentMetadata()
        
        try:
            # Get EXIF data if available
            exif = img.getexif()
            
            if exif:
                # Common EXIF tags
                TAGS = {
                    0x010e: 'ImageDescription',
                    0x010f: 'Make',
                    0x0110: 'Model',
                    0x0131: 'Software',
                    0x013b: 'Artist',
                    0x8298: 'Copyright',
                    0x9003: 'DateTimeOriginal',
                    0x9004: 'DateTimeDigitized'
                }
                
                for tag_id, tag_name in TAGS.items():
                    if tag_id in exif:
                        value = exif[tag_id]
                        
                        if tag_name == 'ImageDescription':
                            metadata.title = str(value)
                        elif tag_name == 'Artist':
                            metadata.author = str(value)
                        elif tag_name == 'Software':
                            metadata.creator = str(value)
                        elif tag_name == 'DateTimeOriginal':
                            metadata.creation_date = str(value)
            
            # Try to get info from filename
            if not metadata.title:
                metadata.title = Path(file_path).stem
            
        except Exception as e:
            logger.warning(f"Image metadata extraction failed", error=str(e))
        
        return metadata
