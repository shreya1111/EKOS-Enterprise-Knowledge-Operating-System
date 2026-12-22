"""DOCX parser using python-docx."""
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from typing import List
import time

from .base_parser import (
    BaseParser, ParsedDocument, DocumentPage, DocumentMetadata,
    DocumentSection, DocumentTable, DocumentImage, DocumentLink, DocumentList
)
from utils import logger


class DOCXParser(BaseParser):
    """Parser for DOCX documents."""
    
    def can_parse(self, file_path: str, mime_type: str) -> bool:
        """Check if file is a DOCX."""
        return (mime_type == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' 
                or file_path.lower().endswith('.docx'))
    
    def parse(self, file_path: str) -> ParsedDocument:
        """Parse DOCX document."""
        start_time = time.time()
        
        try:
            doc = Document(file_path)
            
            # Extract all content
            all_text = []
            paragraphs = []
            headings = []
            tables = []
            lists = []
            sections = []
            links = []
            
            current_section = None
            section_content = []
            
            for element in doc.element.body:
                # Handle paragraphs
                if element.tag.endswith('p'):
                    para = Paragraph(element, doc)
                    text = para.text.strip()
                    
                    if not text:
                        continue
                    
                    all_text.append(text)
                    
                    # Check if heading
                    if para.style.name.startswith('Heading'):
                        headings.append(text)
                        
                        # Save previous section
                        if current_section:
                            current_section.content = '\n'.join(section_content)
                            sections.append(current_section)
                        
                        # Start new section
                        level = int(para.style.name.replace('Heading ', '')) if len(para.style.name) > 7 else 1
                        current_section = DocumentSection(
                            title=text,
                            content="",
                            level=level
                        )
                        section_content = []
                    else:
                        # Regular paragraph
                        if len(text) > 20:
                            paragraphs.append(text)
                        
                        if current_section:
                            section_content.append(text)
                    
                    # Extract hyperlinks
                    for run in para.runs:
                        if hasattr(run, 'hyperlink') and run.hyperlink:
                            links.append(DocumentLink(
                                text=run.text,
                                url=run.hyperlink
                            ))
                
                # Handle tables
                elif element.tag.endswith('tbl'):
                    table = Table(element, doc)
                    doc_table = self._extract_table(table)
                    if doc_table:
                        tables.append(doc_table)
            
            # Save last section
            if current_section:
                current_section.content = '\n'.join(section_content)
                sections.append(current_section)
            
            # Extract lists
            lists = self._extract_lists_from_text('\n'.join(all_text))
            
            # Create single page (DOCX doesn't have pages in the same way)
            full_text = '\n\n'.join(all_text)
            pages = [DocumentPage(
                page_number=1,
                text=full_text
            )]
            
            # Extract metadata
            metadata = self._extract_docx_metadata(doc)
            
            processing_time = time.time() - start_time
            
            return ParsedDocument(
                pages=pages,
                text=self._clean_text(full_text),
                sections=sections,
                paragraphs=paragraphs,
                headings=headings,
                tables=tables,
                images=[],  # TODO: Extract images from DOCX
                lists=lists,
                links=links,
                metadata=metadata,
                requires_ocr=False,
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"DOCX parsing failed", error=str(e), file=file_path)
            raise
    
    def _extract_table(self, table: Table) -> DocumentTable:
        """Extract table from DOCX."""
        rows = []
        headers = None
        
        for i, row in enumerate(table.rows):
            row_data = [cell.text.strip() for cell in row.cells]
            
            if i == 0:
                headers = row_data
            else:
                rows.append(row_data)
        
        return DocumentTable(
            page=1,
            rows=rows,
            headers=headers
        )
    
    def _extract_docx_metadata(self, doc: Document) -> DocumentMetadata:
        """Extract DOCX metadata."""
        metadata = DocumentMetadata()
        
        try:
            core_props = doc.core_properties
            
            metadata.title = core_props.title
            metadata.author = core_props.author
            metadata.subject = core_props.subject
            metadata.keywords = core_props.keywords.split(',') if core_props.keywords else None
            metadata.creator = core_props.author
            metadata.creation_date = str(core_props.created) if core_props.created else None
            metadata.modification_date = str(core_props.modified) if core_props.modified else None
            
        except Exception as e:
            logger.warning(f"DOCX metadata extraction failed", error=str(e))
        
        return metadata
    
    def _extract_lists_from_text(self, text: str) -> List[DocumentList]:
        """Extract lists from text."""
        import re
        
        lists = []
        lines = text.split('\n')
        current_list = []
        is_ordered = False
        
        for line in lines:
            line = line.strip()
            
            # Check for bullet points
            if line.startswith('•') or line.startswith('-') or line.startswith('*'):
                current_list.append(line[1:].strip())
                is_ordered = False
            # Check for numbered lists
            elif re.match(r'^\d+\.', line):
                current_list.append(re.sub(r'^\d+\.\s*', '', line))
                is_ordered = True
            else:
                # End of list
                if current_list and len(current_list) > 1:
                    lists.append(DocumentList(
                        items=current_list,
                        ordered=is_ordered
                    ))
                    current_list = []
        
        # Save last list
        if current_list and len(current_list) > 1:
            lists.append(DocumentList(
                items=current_list,
                ordered=is_ordered
            ))
        
        return lists
