"""Parser factory for document parsing."""
from typing import Optional, List
from pathlib import Path

from .base_parser import BaseParser, ParsedDocument
from .pdf_parser import PDFParser
from .docx_parser import DOCXParser
from .text_parser import TextParser
from .excel_parser import ExcelParser
from .powerpoint_parser import PowerPointParser
from .image_parser import ImageParser
from utils import logger


class ParserFactory:
    """Factory for creating and managing document parsers."""
    
    def __init__(self):
        self._parsers: List[BaseParser] = []
        self._register_default_parsers()
    
    def _register_default_parsers(self):
        """Register all default parsers."""
        self._parsers = [
            PDFParser(),
            DOCXParser(),
            ExcelParser(),
            PowerPointParser(),
            ImageParser(),
            TextParser(),  # Text parser last as fallback
        ]
        
        logger.info("Registered document parsers", count=len(self._parsers))
    
    def register_parser(self, parser: BaseParser):
        """Register a custom parser."""
        self._parsers.insert(0, parser)  # Custom parsers get priority
        logger.info("Registered custom parser", parser=parser.__class__.__name__)
    
    def get_parser(self, file_path: str, mime_type: str) -> Optional[BaseParser]:
        """Get appropriate parser for file."""
        for parser in self._parsers:
            if parser.can_parse(file_path, mime_type):
                logger.debug("Found parser", 
                           file=Path(file_path).name, 
                           parser=parser.__class__.__name__)
                return parser
        
        logger.warning("No parser found", file=file_path, mime_type=mime_type)
        return None
    
    def parse_document(self, file_path: str, mime_type: str) -> ParsedDocument:
        """Parse document using appropriate parser."""
        parser = self.get_parser(file_path, mime_type)
        
        if not parser:
            raise ValueError(f"No parser available for file: {file_path} (type: {mime_type})")
        
        logger.info("Parsing document", 
                   file=Path(file_path).name, 
                   parser=parser.__class__.__name__)
        
        try:
            parsed_doc = parser.parse(file_path)
            
            logger.info("Document parsed successfully",
                       file=Path(file_path).name,
                       parser=parser.parser_name,
                       pages=len(parsed_doc.pages),
                       requires_ocr=parsed_doc.requires_ocr,
                       processing_time=f"{parsed_doc.processing_time:.2f}s")
            
            return parsed_doc
            
        except Exception as e:
            logger.error("Document parsing failed",
                        file=file_path,
                        parser=parser.__class__.__name__,
                        error=str(e))
            raise
    
    def get_supported_formats(self) -> dict:
        """Get all supported file formats."""
        formats = {
            'pdf': ['application/pdf'],
            'docx': ['application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
            'doc': ['application/msword'],
            'xlsx': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'],
            'xls': ['application/vnd.ms-excel'],
            'pptx': ['application/vnd.openxmlformats-officedocument.presentationml.presentation'],
            'ppt': ['application/vnd.ms-powerpoint'],
            'txt': ['text/plain'],
            'md': ['text/markdown'],
            'csv': ['text/csv'],
            'png': ['image/png'],
            'jpg': ['image/jpeg'],
            'jpeg': ['image/jpeg'],
            'gif': ['image/gif'],
            'tiff': ['image/tiff'],
            'bmp': ['image/bmp']
        }
        
        return formats


# Global parser factory instance
parser_factory = ParserFactory()
