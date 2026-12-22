"""Metadata extraction service."""
from typing import Dict, Any, List, Optional
from datetime import datetime
import uuid

from ingestion.parsers.base_parser import ParsedDocument, DocumentMetadata
from models import DocumentMetadata as DBMetadata
from utils import logger


class MetadataExtractor:
    """Service for extracting and enriching document metadata."""
    
    def extract_metadata(
        self,
        parsed_doc: ParsedDocument,
        document_id: str,
        file_info: Optional[Dict[str, Any]] = None
    ) -> List[DBMetadata]:
        """Extract metadata from parsed document."""
        metadata_records = []
        
        # Extract from parser metadata
        parser_meta = parsed_doc.metadata
        
        # Title
        if parser_meta.title:
            metadata_records.append(self._create_record(
                document_id, 'title', parser_meta.title, 'string', 'parser', 95
            ))
        
        # Author
        if parser_meta.author:
            metadata_records.append(self._create_record(
                document_id, 'author', parser_meta.author, 'string', 'parser', 95
            ))
        
        # Subject
        if parser_meta.subject:
            metadata_records.append(self._create_record(
                document_id, 'subject', parser_meta.subject, 'string', 'parser', 95
            ))
        
        # Keywords
        if parser_meta.keywords:
            metadata_records.append(self._create_record(
                document_id, 'keywords', ','.join(parser_meta.keywords), 'array', 'parser', 90
            ))
        
        # Creator
        if parser_meta.creator:
            metadata_records.append(self._create_record(
                document_id, 'creator', parser_meta.creator, 'string', 'parser', 90
            ))
        
        # Producer
        if parser_meta.producer:
            metadata_records.append(self._create_record(
                document_id, 'producer', parser_meta.producer, 'string', 'parser', 90
            ))
        
        # Dates
        if parser_meta.creation_date:
            metadata_records.append(self._create_record(
                document_id, 'creation_date', parser_meta.creation_date, 'date', 'parser', 95
            ))
        
        if parser_meta.modification_date:
            metadata_records.append(self._create_record(
                document_id, 'modification_date', parser_meta.modification_date, 'date', 'parser', 95
            ))
        
        # Language
        if parser_meta.language:
            metadata_records.append(self._create_record(
                document_id, 'language', parser_meta.language, 'string', 'parser', 85
            ))
        elif parsed_doc.text:
            # Detect language from text
            detected_lang = self._detect_language(parsed_doc.text)
            if detected_lang:
                metadata_records.append(self._create_record(
                    document_id, 'language', detected_lang, 'string', 'system', 70
                ))
        
        # Page count
        if parser_meta.page_count:
            metadata_records.append(self._create_record(
                document_id, 'page_count', str(parser_meta.page_count), 'number', 'system', 100
            ))
        
        # Word count
        word_count = len(parsed_doc.text.split()) if parsed_doc.text else 0
        metadata_records.append(self._create_record(
            document_id, 'word_count', str(word_count), 'number', 'system', 100
        ))
        
        # Character count
        char_count = len(parsed_doc.text) if parsed_doc.text else 0
        metadata_records.append(self._create_record(
            document_id, 'character_count', str(char_count), 'number', 'system', 100
        ))
        
        # Structure counts
        metadata_records.append(self._create_record(
            document_id, 'section_count', str(len(parsed_doc.sections)), 'number', 'system', 100
        ))
        
        metadata_records.append(self._create_record(
            document_id, 'table_count', str(len(parsed_doc.tables)), 'number', 'system', 100
        ))
        
        metadata_records.append(self._create_record(
            document_id, 'image_count', str(len(parsed_doc.images)), 'number', 'system', 100
        ))
        
        # OCR metadata
        if parsed_doc.requires_ocr:
            metadata_records.append(self._create_record(
                document_id, 'requires_ocr', 'true', 'boolean', 'system', 100
            ))
        
        if parsed_doc.ocr_confidence:
            metadata_records.append(self._create_record(
                document_id, 'ocr_confidence', str(parsed_doc.ocr_confidence), 'number', 'ocr', 100
            ))
        
        # Extract topics from headings
        if parsed_doc.headings:
            topics = self._extract_topics(parsed_doc.headings)
            if topics:
                metadata_records.append(self._create_record(
                    document_id, 'topics', ','.join(topics), 'array', 'system', 75
                ))
        
        # File info metadata
        if file_info:
            if 'filename' in file_info:
                metadata_records.append(self._create_record(
                    document_id, 'original_filename', file_info['filename'], 'string', 'system', 100
                ))
            
            if 'mime_type' in file_info:
                metadata_records.append(self._create_record(
                    document_id, 'mime_type', file_info['mime_type'], 'string', 'system', 100
                ))
            
            if 'file_size' in file_info:
                metadata_records.append(self._create_record(
                    document_id, 'file_size', str(file_info['file_size']), 'number', 'system', 100
                ))
        
        logger.info("Metadata extracted", 
                   document_id=document_id, 
                   record_count=len(metadata_records))
        
        return metadata_records
    
    def _create_record(
        self,
        document_id: str,
        key: str,
        value: str,
        value_type: str,
        source: str,
        confidence: int
    ) -> DBMetadata:
        """Create metadata record."""
        return DBMetadata(
            id=str(uuid.uuid4()),
            document_id=document_id,
            key=key,
            value=value,
            value_type=value_type,
            source=source,
            confidence=confidence
        )
    
    def _detect_language(self, text: str) -> Optional[str]:
        """Detect text language."""
        if not text or len(text) < 50:
            return None
        
        try:
            from langdetect import detect
            lang = detect(text[:1000])  # Sample first 1000 chars
            return lang
        except:
            return None
    
    def _extract_topics(self, headings: List[str]) -> List[str]:
        """Extract topics from headings."""
        topics = []
        
        for heading in headings[:10]:  # Top 10 headings
            # Clean heading
            heading = heading.strip()
            
            # Skip very short or very long
            if len(heading) < 3 or len(heading) > 100:
                continue
            
            # Skip numbers
            if heading.isdigit():
                continue
            
            topics.append(heading)
        
        return topics
    
    def enrich_metadata(
        self,
        document_id: str,
        additional_metadata: Dict[str, Any]
    ) -> List[DBMetadata]:
        """Add user-provided or enriched metadata."""
        records = []
        
        for key, value in additional_metadata.items():
            # Determine value type
            value_type = 'string'
            if isinstance(value, (int, float)):
                value_type = 'number'
            elif isinstance(value, bool):
                value_type = 'boolean'
            elif isinstance(value, list):
                value_type = 'array'
                value = ','.join(str(v) for v in value)
            elif isinstance(value, dict):
                value_type = 'object'
                import json
                value = json.dumps(value)
            
            records.append(self._create_record(
                document_id, key, str(value), value_type, 'user', 100
            ))
        
        return records


# Global metadata extractor instance
metadata_extractor = MetadataExtractor()
