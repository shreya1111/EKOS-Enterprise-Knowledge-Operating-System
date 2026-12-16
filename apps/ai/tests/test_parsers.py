"""Tests for document parsers."""
import pytest
import sys
from pathlib import Path
from typing import List, Dict
sys.path.insert(0, '..')

from ingestion.parsers import (
    base_parser,
    text_parser,
    pdf_parser,
    docx_parser,
    excel_parser,
    powerpoint_parser,
    image_parser
)
from ingestion.parsers.parser_factory import ParserFactory
from ingestion.parsers.base_parser import (
    ContentType,
    DocumentLink,
    DocumentImage,
    DocumentTable,
    DocumentList,
    DocumentSection,
    DocumentPage,
    DocumentMetadata,
    ParsedDocument
)


class TestBaseParserDataClasses:
    """Test base parser data classes."""
    
    def test_document_link(self):
        """Test DocumentLink dataclass."""
        link = DocumentLink(text="Example", url="https://example.com", page=1)
        assert link.text == "Example"
        assert link.url == "https://example.com"
        assert link.page == 1
    
    def test_document_image(self):
        """Test DocumentImage dataclass."""
        img = DocumentImage(page=1, bbox=(0, 0, 100, 100), caption="Test")
        assert img.page == 1
        assert img.bbox == (0, 0, 100, 100)
        assert img.caption == "Test"
    
    def test_document_table(self):
        """Test DocumentTable dataclass."""
        table = DocumentTable(
            page=1,
            rows=[["A", "B"], ["C", "D"]],
            headers=["Col1", "Col2"]
        )
        assert table.page == 1
        assert len(table.rows) == 2
        assert table.headers == ["Col1", "Col2"]
    
    def test_document_list(self):
        """Test DocumentList dataclass."""
        doc_list = DocumentList(items=["Item 1", "Item 2"], ordered=True, page=1)
        assert len(doc_list.items) == 2
        assert doc_list.ordered is True
    
    def test_document_section(self):
        """Test DocumentSection dataclass."""
        section = DocumentSection(title="Introduction", content="Test content", level=1, page=1)
        assert section.title == "Introduction"
        assert section.level == 1
        assert len(section.subsections) == 0
    
    def test_document_metadata(self):
        """Test DocumentMetadata dataclass."""
        metadata = DocumentMetadata(
            title="Test Doc",
            author="Test Author",
            page_count=5
        )
        assert metadata.title == "Test Doc"
        assert metadata.author == "Test Author"
        assert metadata.page_count == 5


class TestTextParser:
    """Test text file parser."""
    
    def test_can_parse_text(self):
        """Test text file detection."""
        parser = text_parser.TextParser()
        assert parser.can_parse("document.txt", "text/plain")
        assert parser.can_parse("document.md", "text/markdown")
        assert not parser.can_parse("document.pdf", "application/pdf")
    
    def test_parse_simple_text(self, tmp_path):
        """Test parsing simple text file."""
        # Create test file
        test_file = tmp_path / "test.txt"
        test_content = "This is a test.\nSecond line.\nThird line."
        test_file.write_text(test_content)
        
        parser = text_parser.TextParser()
        result = parser.parse(str(test_file))
        
        assert isinstance(result, ParsedDocument)
        assert len(result.pages) > 0
        assert "test" in result.text.lower()
        assert result.parser_name == "TextParser"
    
    def test_parse_markdown(self, tmp_path):
        """Test parsing markdown file."""
        test_file = tmp_path / "test.md"
        markdown_content = """# Title
## Subtitle
This is a paragraph.

- List item 1
- List item 2
"""
        test_file.write_text(markdown_content)
        
        parser = text_parser.TextParser()
        result = parser.parse(str(test_file))
        
        assert isinstance(result, ParsedDocument)
        assert "Title" in result.text
        assert len(result.headings) > 0


class TestPDFParser:
    """Test PDF parser."""
    
    def test_can_parse_pdf(self):
        """Test PDF file detection."""
        parser = pdf_parser.PDFParser()
        assert parser.can_parse("document.pdf", "application/pdf")
        assert not parser.can_parse("document.txt", "text/plain")


class TestDOCXParser:
    """Test DOCX parser."""
    
    def test_can_parse_docx(self):
        """Test DOCX file detection."""
        parser = docx_parser.DOCXParser()
        assert parser.can_parse("document.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        assert not parser.can_parse("document.pdf", "application/pdf")


class TestExcelParser:
    """Test Excel parser."""
    
    def test_can_parse_excel(self):
        """Test Excel file detection."""
        parser = excel_parser.ExcelParser()
        assert parser.can_parse("spreadsheet.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        assert parser.can_parse("spreadsheet.xls", "application/vnd.ms-excel")
        assert not parser.can_parse("document.pdf", "application/pdf")


class TestPowerPointParser:
    """Test PowerPoint parser."""
    
    def test_can_parse_pptx(self):
        """Test PowerPoint file detection."""
        parser = powerpoint_parser.PowerPointParser()
        assert parser.can_parse("presentation.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation")
        assert not parser.can_parse("document.pdf", "application/pdf")


class TestImageParser:
    """Test image parser."""
    
    def test_can_parse_images(self):
        """Test image file detection."""
        parser = image_parser.ImageParser()
        assert parser.can_parse("photo.jpg", "image/jpeg")
        assert parser.can_parse("photo.png", "image/png")
        assert parser.can_parse("photo.gif", "image/gif")
        assert not parser.can_parse("document.pdf", "application/pdf")


class TestParserFactory:
    """Test parser factory."""
    
    def test_get_parser_for_text(self):
        """Test getting parser for text file."""
        factory = ParserFactory()
        parser = factory.get_parser("document.txt", "text/plain")
        assert isinstance(parser, text_parser.TextParser)
    
    def test_get_parser_for_pdf(self):
        """Test getting parser for PDF file."""
        factory = ParserFactory()
        parser = factory.get_parser("document.pdf", "application/pdf")
        assert isinstance(parser, pdf_parser.PDFParser)
    
    def test_get_parser_for_docx(self):
        """Test getting parser for DOCX file."""
        factory = ParserFactory()
        parser = factory.get_parser("document.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        assert isinstance(parser, docx_parser.DOCXParser)
    
    def test_get_parser_for_excel(self):
        """Test getting parser for Excel file."""
        factory = ParserFactory()
        parser = factory.get_parser("spreadsheet.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        assert isinstance(parser, excel_parser.ExcelParser)
    
    def test_get_parser_for_pptx(self):
        """Test getting parser for PowerPoint file."""
        factory = ParserFactory()
        parser = factory.get_parser("presentation.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation")
        assert isinstance(parser, powerpoint_parser.PowerPointParser)
    
    def test_get_parser_for_image(self):
        """Test getting parser for image file."""
        factory = ParserFactory()
        parser = factory.get_parser("photo.jpg", "image/jpeg")
        assert isinstance(parser, image_parser.ImageParser)
    
    def test_unsupported_file_type(self):
        """Test unsupported file type."""
        factory = ParserFactory()
        parser = factory.get_parser("unknown.xyz", "application/unknown")
        assert parser is None
    
    def test_list_supported_formats(self):
        """Test listing supported formats."""
        factory = ParserFactory()
        formats = factory.get_supported_formats()
        assert isinstance(formats, dict)
        assert len(formats) > 0
        assert 'txt' in formats
        assert 'application/pdf' in formats['pdf']


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
