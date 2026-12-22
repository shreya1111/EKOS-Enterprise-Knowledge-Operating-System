"""Text parser for TXT, MD, CSV files."""
import time
import csv
from pathlib import Path
from typing import List, Dict

from .base_parser import (
    BaseParser, ParsedDocument, DocumentPage, DocumentMetadata,
    DocumentSection, DocumentTable, DocumentList
)
from utils import logger


class TextParser(BaseParser):
    """Parser for plain text, markdown, and CSV files."""
    
    def can_parse(self, file_path: str, mime_type: str) -> bool:
        """Check if file is text-based."""
        ext = Path(file_path).suffix.lower()
        return ext in ['.txt', '.md', '.markdown', '.csv'] or mime_type.startswith('text/')
    
    def parse(self, file_path: str) -> ParsedDocument:
        """Parse text document."""
        start_time = time.time()
        
        ext = Path(file_path).suffix.lower()
        
        if ext == '.csv':
            return self._parse_csv(file_path, start_time)
        elif ext in ['.md', '.markdown']:
            return self._parse_markdown(file_path, start_time)
        else:
            return self._parse_plain_text(file_path, start_time)
    
    def _parse_plain_text(self, file_path: str, start_time: float) -> ParsedDocument:
        """Parse plain text file."""
        try:
            # Try different encodings
            for encoding in ['utf-8', 'latin-1', 'cp1252']:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        text = f.read()
                    break
                except UnicodeDecodeError:
                    continue
            else:
                # Fallback: read as binary and decode with errors='replace'
                with open(file_path, 'rb') as f:
                    text = f.read().decode('utf-8', errors='replace')
            
            # Extract paragraphs
            paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
            
            # Single page
            pages = [DocumentPage(
                page_number=1,
                text=text
            )]
            
            processing_time = time.time() - start_time
            
            return ParsedDocument(
                pages=pages,
                text=self._clean_text(text),
                sections=[],
                paragraphs=paragraphs,
                headings=[],
                tables=[],
                images=[],
                lists=[],
                links=[],
                metadata=DocumentMetadata(),
                requires_ocr=False,
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"Text parsing failed", error=str(e), file=file_path)
            raise
    
    def _parse_markdown(self, file_path: str, start_time: float) -> ParsedDocument:
        """Parse markdown file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()
            
            import re
            
            # Extract headings
            headings = re.findall(r'^#+\s+(.+)$', text, re.MULTILINE)
            
            # Extract sections
            sections = []
            section_pattern = r'^(#+)\s+(.+?)$'
            
            parts = re.split(section_pattern, text, flags=re.MULTILINE)
            
            for i in range(1, len(parts), 3):
                if i+1 < len(parts):
                    level = len(parts[i])
                    title = parts[i+1]
                    content = parts[i+2] if i+2 < len(parts) else ""
                    
                    sections.append(DocumentSection(
                        title=title.strip(),
                        content=content.strip(),
                        level=level
                    ))
            
            # Extract lists
            lists = self._extract_md_lists(text)
            
            # Extract links
            links = []
            link_pattern = r'\[([^\]]+)\]\(([^\)]+)\)'
            for match in re.finditer(link_pattern, text):
                from .base_parser import DocumentLink
                links.append(DocumentLink(
                    text=match.group(1),
                    url=match.group(2)
                ))
            
            # Paragraphs
            paragraphs = [p.strip() for p in text.split('\n\n') if p.strip() and not p.strip().startswith('#')]
            
            pages = [DocumentPage(page_number=1, text=text)]
            
            processing_time = time.time() - start_time
            
            return ParsedDocument(
                pages=pages,
                text=self._clean_text(text),
                sections=sections,
                paragraphs=paragraphs,
                headings=headings,
                tables=[],
                images=[],
                lists=lists,
                links=links,
                metadata=DocumentMetadata(),
                requires_ocr=False,
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"Markdown parsing failed", error=str(e), file=file_path)
            raise
    
    def _parse_csv(self, file_path: str, start_time: float) -> ParsedDocument:
        """Parse CSV file as a table."""
        try:
            with open(file_path, 'r', encoding='utf-8', newline='') as f:
                reader = csv.reader(f)
                rows = list(reader)
            
            if not rows:
                raise ValueError("Empty CSV file")
            
            # First row as headers
            headers = rows[0]
            data_rows = rows[1:]
            
            table = DocumentTable(
                page=1,
                rows=data_rows,
                headers=headers
            )
            
            # Convert to text
            text = '\n'.join([','.join(row) for row in rows])
            
            pages = [DocumentPage(page_number=1, text=text)]
            
            processing_time = time.time() - start_time
            
            return ParsedDocument(
                pages=pages,
                text=self._clean_text(text),
                sections=[],
                paragraphs=[],
                headings=[],
                tables=[table],
                images=[],
                lists=[],
                links=[],
                metadata=DocumentMetadata(),
                requires_ocr=False,
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"CSV parsing failed", error=str(e), file=file_path)
            raise
    
    def _extract_md_lists(self, text: str) -> List[DocumentList]:
        """Extract lists from markdown."""
        import re
        
        lists = []
        lines = text.split('\n')
        current_list = []
        is_ordered = False
        
        for line in lines:
            line = line.strip()
            
            # Check for unordered list
            if re.match(r'^[-*+]\s+', line):
                current_list.append(re.sub(r'^[-*+]\s+', '', line))
                is_ordered = False
            # Check for ordered list
            elif re.match(r'^\d+\.\s+', line):
                current_list.append(re.sub(r'^\d+\.\s+', '', line))
                is_ordered = True
            else:
                if current_list and len(current_list) > 1:
                    lists.append(DocumentList(
                        items=current_list,
                        ordered=is_ordered
                    ))
                    current_list = []
        
        if current_list and len(current_list) > 1:
            lists.append(DocumentList(
                items=current_list,
                ordered=is_ordered
            ))
        
        return lists
