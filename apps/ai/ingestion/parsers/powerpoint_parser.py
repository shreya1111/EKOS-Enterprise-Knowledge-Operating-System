"""PowerPoint parser using python-pptx."""
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pathlib import Path
import time
from typing import List

from .base_parser import (
    BaseParser, ParsedDocument, DocumentPage, DocumentMetadata,
    DocumentSection, DocumentTable, DocumentImage, DocumentList
)
from utils import logger


class PowerPointParser(BaseParser):
    """Parser for PowerPoint documents."""
    
    def can_parse(self, file_path: str, mime_type: str) -> bool:
        """Check if file is PowerPoint."""
        ext = Path(file_path).suffix.lower()
        return (ext in ['.pptx', '.ppt'] or 
                mime_type in ['application/vnd.openxmlformats-officedocument.presentationml.presentation',
                            'application/vnd.ms-powerpoint'])
    
    def parse(self, file_path: str) -> ParsedDocument:
        """Parse PowerPoint document."""
        start_time = time.time()
        
        try:
            prs = Presentation(file_path)
            
            pages = []
            sections = []
            paragraphs = []
            headings = []
            tables = []
            images = []
            lists = []
            all_text = []
            
            # Process each slide
            for slide_idx, slide in enumerate(prs.slides, 1):
                slide_text = []
                slide_title = None
                
                # Extract text from shapes
                for shape in slide.shapes:
                    # Title
                    if hasattr(shape, "text") and shape.name.startswith("Title"):
                        slide_title = shape.text
                        headings.append(shape.text)
                        slide_text.append(shape.text)
                    
                    # Text frame
                    elif hasattr(shape, "text_frame"):
                        text = self._extract_text_from_frame(shape.text_frame)
                        if text:
                            slide_text.append(text)
                            
                            # Check for lists
                            if self._is_list(shape.text_frame):
                                list_items = self._extract_list_items(shape.text_frame)
                                if list_items:
                                    lists.append(DocumentList(
                                        items=list_items,
                                        ordered=False,
                                        page=slide_idx
                                    ))
                    
                    # Table
                    elif shape.shape_type == MSO_SHAPE_TYPE.TABLE:
                        table = self._extract_table(shape.table, slide_idx)
                        if table:
                            tables.append(table)
                    
                    # Picture
                    elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                        try:
                            image = DocumentImage(
                                page=slide_idx,
                                format=shape.image.content_type.split('/')[-1]
                            )
                            images.append(image)
                        except:
                            pass
                
                # Combine slide text
                slide_content = '\n'.join(slide_text)
                all_text.append(slide_content)
                
                # Create page
                pages.append(DocumentPage(
                    page_number=slide_idx,
                    text=slide_content
                ))
                
                # Create section
                if slide_title:
                    sections.append(DocumentSection(
                        title=slide_title,
                        content=slide_content,
                        level=1,
                        page=slide_idx
                    ))
                
                # Extract paragraphs (non-title, non-list text)
                for line in slide_text:
                    if line and len(line) > 20 and line not in headings:
                        paragraphs.append(line)
            
            # Extract metadata
            metadata = self._extract_pptx_metadata(prs)
            metadata.page_count = len(pages)
            
            full_text = '\n\n'.join(all_text)
            
            processing_time = time.time() - start_time
            
            return ParsedDocument(
                pages=pages,
                text=self._clean_text(full_text),
                sections=sections,
                paragraphs=paragraphs,
                headings=headings,
                tables=tables,
                images=images,
                lists=lists,
                links=[],
                metadata=metadata,
                requires_ocr=False,
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"PowerPoint parsing failed", error=str(e), file=file_path)
            raise
    
    def _extract_text_from_frame(self, text_frame) -> str:
        """Extract text from text frame."""
        text_parts = []
        
        for paragraph in text_frame.paragraphs:
            para_text = paragraph.text.strip()
            if para_text:
                text_parts.append(para_text)
        
        return '\n'.join(text_parts)
    
    def _is_list(self, text_frame) -> bool:
        """Check if text frame contains a list."""
        bullet_count = 0
        
        for paragraph in text_frame.paragraphs:
            if paragraph.level > 0 or len(paragraph.runs) > 0:
                bullet_count += 1
        
        return bullet_count > 1
    
    def _extract_list_items(self, text_frame) -> List[str]:
        """Extract list items from text frame."""
        items = []
        
        for paragraph in text_frame.paragraphs:
            text = paragraph.text.strip()
            if text:
                items.append(text)
        
        return items
    
    def _extract_table(self, table, page: int) -> DocumentTable:
        """Extract table from PowerPoint."""
        rows = []
        headers = None
        
        for row_idx, row in enumerate(table.rows):
            row_data = [cell.text.strip() for cell in row.cells]
            
            if row_idx == 0:
                headers = row_data
            else:
                rows.append(row_data)
        
        return DocumentTable(
            page=page,
            rows=rows,
            headers=headers
        )
    
    def _extract_pptx_metadata(self, prs: Presentation) -> DocumentMetadata:
        """Extract PowerPoint metadata."""
        metadata = DocumentMetadata()
        
        try:
            core_props = prs.core_properties
            
            metadata.title = core_props.title
            metadata.author = core_props.author
            metadata.subject = core_props.subject
            metadata.keywords = core_props.keywords.split(',') if core_props.keywords else None
            metadata.creator = core_props.author
            metadata.creation_date = str(core_props.created) if core_props.created else None
            metadata.modification_date = str(core_props.modified) if core_props.modified else None
            
        except Exception as e:
            logger.warning(f"PowerPoint metadata extraction failed", error=str(e))
        
        return metadata
