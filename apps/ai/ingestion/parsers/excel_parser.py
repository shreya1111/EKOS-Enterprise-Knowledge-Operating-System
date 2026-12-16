"""Excel parser using openpyxl."""
import openpyxl
from openpyxl.utils import get_column_letter
from pathlib import Path
import time
from typing import List

from .base_parser import (
    BaseParser, ParsedDocument, DocumentPage, DocumentMetadata,
    DocumentSection, DocumentTable
)
from utils import logger


class ExcelParser(BaseParser):
    """Parser for Excel documents."""
    
    def can_parse(self, file_path: str, mime_type: str) -> bool:
        """Check if file is Excel."""
        ext = Path(file_path).suffix.lower()
        return (ext in ['.xlsx', '.xls', '.xlsm'] or 
                mime_type in ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                            'application/vnd.ms-excel'])
    
    def parse(self, file_path: str) -> ParsedDocument:
        """Parse Excel document."""
        start_time = time.time()
        
        try:
            # Load workbook
            workbook = openpyxl.load_workbook(file_path, data_only=True, read_only=True)
            
            pages = []
            sections = []
            tables = []
            all_text = []
            
            # Process each sheet
            for sheet_index, sheet_name in enumerate(workbook.sheetnames, 1):
                sheet = workbook[sheet_name]
                
                # Extract sheet as table
                table_data = self._extract_sheet_table(sheet)
                
                if table_data['rows']:
                    # Create table
                    tables.append(DocumentTable(
                        page=sheet_index,
                        rows=table_data['rows'],
                        headers=table_data['headers']
                    ))
                    
                    # Convert table to text
                    sheet_text = self._table_to_text(table_data)
                    all_text.append(sheet_text)
                    
                    # Create page for each sheet
                    pages.append(DocumentPage(
                        page_number=sheet_index,
                        text=sheet_text
                    ))
                    
                    # Create section for each sheet
                    sections.append(DocumentSection(
                        title=sheet_name,
                        content=sheet_text,
                        level=1,
                        page=sheet_index
                    ))
            
            workbook.close()
            
            # Extract metadata
            metadata = self._extract_excel_metadata(file_path)
            metadata.page_count = len(pages)
            
            full_text = '\n\n'.join(all_text)
            
            processing_time = time.time() - start_time
            
            return ParsedDocument(
                pages=pages,
                text=self._clean_text(full_text),
                sections=sections,
                paragraphs=[],
                headings=[sheet_name for sheet_name in workbook.sheetnames],
                tables=tables,
                images=[],
                lists=[],
                links=[],
                metadata=metadata,
                requires_ocr=False,
                parser_name=self.parser_name,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"Excel parsing failed", error=str(e), file=file_path)
            raise
    
    def _extract_sheet_table(self, sheet) -> dict:
        """Extract sheet data as table."""
        rows = []
        headers = None
        
        # Get dimensions
        max_row = sheet.max_row
        max_col = sheet.max_column
        
        if max_row == 0 or max_col == 0:
            return {'rows': [], 'headers': None}
        
        # Read all rows
        for row_idx, row in enumerate(sheet.iter_rows(values_only=True), 1):
            # Convert to strings and filter None
            row_data = [str(cell) if cell is not None else '' for cell in row]
            
            # Skip completely empty rows
            if not any(row_data):
                continue
            
            if row_idx == 1:
                # First row as headers
                headers = row_data
            else:
                rows.append(row_data)
        
        return {'rows': rows, 'headers': headers}
    
    def _table_to_text(self, table_data: dict) -> str:
        """Convert table to readable text."""
        lines = []
        
        if table_data['headers']:
            lines.append(' | '.join(table_data['headers']))
            lines.append('-' * 80)
        
        for row in table_data['rows']:
            lines.append(' | '.join(row))
        
        return '\n'.join(lines)
    
    def _extract_excel_metadata(self, file_path: str) -> DocumentMetadata:
        """Extract Excel metadata."""
        metadata = DocumentMetadata()
        
        try:
            workbook = openpyxl.load_workbook(file_path, read_only=True)
            props = workbook.properties
            
            if props:
                metadata.title = props.title
                metadata.author = props.creator
                metadata.subject = props.subject
                metadata.keywords = props.keywords.split(',') if props.keywords else None
                metadata.creator = props.creator
                metadata.creation_date = str(props.created) if props.created else None
                metadata.modification_date = str(props.modified) if props.modified else None
            
            workbook.close()
            
        except Exception as e:
            logger.warning(f"Excel metadata extraction failed", error=str(e))
        
        return metadata
