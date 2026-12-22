"""PDF parser using PyMuPDF and pdfplumber."""
import fitz  # PyMuPDF
import pdfplumber
from typing import List, Optional
import re
import time

from .base_parser import (
    BaseParser, ParsedDocument, DocumentPage, DocumentMetadata,
    DocumentSection, DocumentTable, DocumentImage, DocumentLink, DocumentList
)
from utils import logger


class PDFParser(BaseParser):
    """Parser for PDF documents."""
    
    def can_parse(self, file_path: str, mime_type: str) -> bool:
        """Check if file is a PDF."""
        return mime_type == 'application/pdf' or file_path.lower().endswith('.pdf')
    
    def parse(self, file_path: str) -> ParsedDocument:
        """Parse PDF document."""
        start_time = time.time()
        
        try:
            # Open with PyMuPDF for text and images
            doc_fitz = fitz.open(file_path)
            
            # Extract pages
            pages = []
            all_text = []
            all_images = []
            all_links = []
            
            for page_num in range(len(doc_fitz)):
                page = doc_fitz[page_num]
                
                # Extract text
                page_text = page.get_text()
                all_text.append(page_text)
                
                # Extract images
                page_images = self._extract_images(page, page_num + 1)
                all_images.extend(page_images)
                
                # Extract links
                page_links = self._extract_links(page, page_num + 1)
                all_links.extend(page_links)
                
                # Create page object
                doc_page = DocumentPage(
                    page_number=page_num + 1,
                    text=page_text,
                    width=page.rect.width,
                    height=page.rect.height,
                    rotation=page.rotation,
                    images=page_images
                )
                pages.append(doc_page)
            
            # Extract tables with pdfplumber
            tables = self._extract_tables(file_path)
            
            # Extract metadata
            metadata = self._extract_metadata_fitz(doc_fitz)
            metadata.page_count = len(doc_fitz)
            
            # Check if OCR needed (minimal text)
            full_text = "\n\n".join(all_text)
            requires_ocr = self._check_ocr_needed(full_text, len(doc_fitz))
            
            # Extract structure
            sections = self._extract_sections(full_text)
            headings = self._extract_headings(full_text)
            paragraphs = self._extract_paragraphs(full_text)
            lists = self._extract_lists(full_text)
            
            doc_fitz.close()
            
            processing_time = time.time() - start_time
            
            return ParsedDocument(
                pages=pages,
                text=self._clean_text(full_text),
                sections=sections,
                paragraphs=paragraphs,
                headings=headings,
                tables=tables,
                images=all_images,
                lists=lists,
                links=all_links,
                metadata=metadata,
                requires_ocr=requires_ocr,
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"PDF parsing failed", error=str(e), file=file_path)
            raise
    
    def _extract_images(self, page, page_num: int) -> List[DocumentImage]:
        """Extract images from PDF page."""
        images = []
        
        try:
            image_list = page.get_images()
            
            for img_index, img in enumerate(image_list):
                xref = img[0]
                
                try:
                    base_image = page.parent.extract_image(xref)
                    
                    images.append(DocumentImage(
                        page=page_num,
                        image_data=base_image["image"],
                        format=base_image["ext"],
                        bbox=None
                    ))
                except:
                    # Skip problematic images
                    continue
                    
        except Exception as e:
            logger.warning(f"Image extraction failed for page {page_num}", error=str(e))
        
        return images
    
    def _extract_links(self, page, page_num: int) -> List[DocumentLink]:
        """Extract hyperlinks from PDF page."""
        links = []
        
        try:
            for link in page.get_links():
                if 'uri' in link:
                    links.append(DocumentLink(
                        text="",
                        url=link['uri'],
                        page=page_num
                    ))
        except Exception as e:
            logger.warning(f"Link extraction failed for page {page_num}", error=str(e))
        
        return links
    
    def _extract_tables(self, file_path: str) -> List[DocumentTable]:
        """Extract tables using pdfplumber."""
        tables = []
        
        try:
            with pdfplumber.open(file_path) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    page_tables = page.extract_tables()
                    
                    for table in page_tables:
                        if table and len(table) > 0:
                            # First row as headers
                            headers = table[0] if table else None
                            rows = table[1:] if len(table) > 1 else []
                            
                            tables.append(DocumentTable(
                                page=page_num,
                                rows=rows,
                                headers=headers
                            ))
        except Exception as e:
            logger.warning(f"Table extraction failed", error=str(e))
        
        return tables
    
    def _extract_metadata_fitz(self, doc) -> DocumentMetadata:
        """Extract PDF metadata."""
        metadata = DocumentMetadata()
        
        try:
            meta_dict = doc.metadata
            
            if meta_dict:
                metadata.title = meta_dict.get('title')
                metadata.author = meta_dict.get('author')
                metadata.subject = meta_dict.get('subject')
                metadata.keywords = meta_dict.get('keywords', '').split(',') if meta_dict.get('keywords') else None
                metadata.creator = meta_dict.get('creator')
                metadata.producer = meta_dict.get('producer')
                metadata.creation_date = meta_dict.get('creationDate')
                metadata.modification_date = meta_dict.get('modDate')
                
        except Exception as e:
            logger.warning(f"Metadata extraction failed", error=str(e))
        
        return metadata
    
    def _check_ocr_needed(self, text: str, page_count: int) -> bool:
        """Check if document needs OCR (scanned/image PDF)."""
        if not text or len(text.strip()) < 100:
            return True
        
        # Check text density
        words = text.split()
        words_per_page = len(words) / page_count if page_count > 0 else 0
        
        # If less than 50 words per page, likely scanned
        return words_per_page < 50
    
    def _extract_sections(self, text: str) -> List[DocumentSection]:
        """Extract document sections based on headings."""
        sections = []
        
        # Simple heading detection (lines in ALL CAPS or starting with numbers)
        lines = text.split('\n')
        current_section = None
        current_content = []
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if line is a heading
            if self._is_heading(line):
                # Save previous section
                if current_section:
                    current_section.content = '\n'.join(current_content)
                    sections.append(current_section)
                
                # Start new section
                current_section = DocumentSection(
                    title=line,
                    content="",
                    level=1
                )
                current_content = []
            elif current_section:
                current_content.append(line)
        
        # Save last section
        if current_section:
            current_section.content = '\n'.join(current_content)
            sections.append(current_section)
        
        return sections
    
    def _is_heading(self, line: str) -> bool:
        """Check if line is likely a heading."""
        if len(line) < 3 or len(line) > 200:
            return False
        
        # All caps (at least 60% uppercase)
        if sum(1 for c in line if c.isupper()) / len(line) > 0.6:
            return True
        
        # Starts with number (1., 1.1, etc.)
        if re.match(r'^\d+\.', line):
            return True
        
        return False
    
    def _extract_headings(self, text: str) -> List[str]:
        """Extract headings from text."""
        headings = []
        
        for line in text.split('\n'):
            line = line.strip()
            if self._is_heading(line):
                headings.append(line)
        
        return headings
    
    def _extract_paragraphs(self, text: str) -> List[str]:
        """Extract paragraphs from text."""
        # Split on double newlines
        paragraphs = re.split(r'\n\s*\n', text)
        
        # Clean and filter
        paragraphs = [p.strip() for p in paragraphs if p.strip() and len(p.strip()) > 20]
        
        return paragraphs
    
    def _extract_lists(self, text: str) -> List[DocumentList]:
        """Extract lists from text."""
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
                if current_list:
                    lists.append(DocumentList(
                        items=current_list,
                        ordered=is_ordered
                    ))
                    current_list = []
        
        # Save last list
        if current_list:
            lists.append(DocumentList(
                items=current_list,
                ordered=is_ordered
            ))
        
        return lists
