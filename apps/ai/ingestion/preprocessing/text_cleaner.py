"""Text preprocessing and cleaning service."""
import re
from typing import List, Optional
import unicodedata

from utils import logger


class TextCleaner:
    """Service for cleaning and normalizing extracted text."""
    
    def clean_text(
        self,
        text: str,
        remove_headers: bool = True,
        remove_footers: bool = True,
        normalize_whitespace: bool = True,
        normalize_unicode: bool = True,
        fix_broken_words: bool = True,
        remove_page_numbers: bool = True
    ) -> str:
        """Clean and normalize text."""
        if not text:
            return ""
        
        original_length = len(text)
        
        # Normalize unicode
        if normalize_unicode:
            text = self._normalize_unicode(text)
        
        # Remove null bytes
        text = text.replace('\x00', '')
        
        # Fix broken OCR words
        if fix_broken_words:
            text = self._fix_broken_words(text)
        
        # Remove headers and footers
        if remove_headers or remove_footers:
            text = self._remove_headers_footers(text, remove_headers, remove_footers)
        
        # Remove page numbers
        if remove_page_numbers:
            text = self._remove_page_numbers(text)
        
        # Normalize whitespace
        if normalize_whitespace:
            text = self._normalize_whitespace(text)
        
        # Remove excessive newlines
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        cleaned_length = len(text)
        
        logger.debug("Text cleaned",
                    original_length=original_length,
                    cleaned_length=cleaned_length,
                    reduction_percent=f"{((original_length - cleaned_length) / original_length * 100):.1f}%")
        
        return text.strip()
    
    def _normalize_unicode(self, text: str) -> str:
        """Normalize unicode characters."""
        # Normalize to NFC form
        text = unicodedata.normalize('NFC', text)
        
        # Replace common problematic characters
        replacements = {
            '\u2018': "'",  # Left single quote
            '\u2019': "'",  # Right single quote
            '\u201c': '"',  # Left double quote
            '\u201d': '"',  # Right double quote
            '\u2013': '-',  # En dash
            '\u2014': '-',  # Em dash
            '\u2026': '...',  # Ellipsis
            '\u00a0': ' ',  # Non-breaking space
            '\u200b': '',   # Zero-width space
            '\ufeff': '',   # Zero-width no-break space
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        return text
    
    def _normalize_whitespace(self, text: str) -> str:
        """Normalize whitespace."""
        # Replace tabs with spaces
        text = text.replace('\t', ' ')
        
        # Replace multiple spaces with single space
        text = re.sub(r' +', ' ', text)
        
        # Fix spaces around newlines
        text = re.sub(r' *\n *', '\n', text)
        
        return text
    
    def _fix_broken_words(self, text: str) -> str:
        """Fix words broken by OCR or PDF extraction."""
        # Fix hyphenated line breaks
        text = re.sub(r'(\w+)-\s*\n\s*(\w+)', r'\1\2', text)
        
        # Fix broken words at line breaks (common in PDFs)
        # Example: "docu-\nment" -> "document"
        text = re.sub(r'(\w+)\s*\n\s*(\w+)', lambda m: 
                     f"{m.group(1)}{m.group(2)}" if len(m.group(2)) > 0 and m.group(2)[0].islower() 
                     else f"{m.group(1)}\n{m.group(2)}", text)
        
        return text
    
    def _remove_headers_footers(
        self,
        text: str,
        remove_headers: bool,
        remove_footers: bool
    ) -> str:
        """Remove repeated headers and footers."""
        lines = text.split('\n')
        
        if len(lines) < 10:
            return text  # Too short to have meaningful headers/footers
        
        # Find repeated patterns at start (headers) and end (footers)
        header_candidates = {}
        footer_candidates = {}
        
        # Sample every ~50 lines (approximate page breaks)
        page_size = 50
        num_pages = max(len(lines) // page_size, 1)
        
        for page in range(num_pages):
            start_idx = page * page_size
            end_idx = min((page + 1) * page_size, len(lines))
            
            if end_idx - start_idx < 10:
                continue
            
            # Check first 3 lines (potential header)
            if remove_headers:
                for i in range(min(3, end_idx - start_idx)):
                    line = lines[start_idx + i].strip()
                    if line and len(line) < 100:  # Headers are usually short
                        header_candidates[line] = header_candidates.get(line, 0) + 1
            
            # Check last 3 lines (potential footer)
            if remove_footers:
                for i in range(min(3, end_idx - start_idx)):
                    line = lines[end_idx - 1 - i].strip()
                    if line and len(line) < 100:
                        footer_candidates[line] = footer_candidates.get(line, 0) + 1
        
        # Remove lines that appear in >50% of pages
        threshold = num_pages * 0.5
        headers_to_remove = {line for line, count in header_candidates.items() if count > threshold}
        footers_to_remove = {line for line, count in footer_candidates.items() if count > threshold}
        
        # Filter lines
        filtered_lines = []
        for line in lines:
            line_stripped = line.strip()
            if line_stripped not in headers_to_remove and line_stripped not in footers_to_remove:
                filtered_lines.append(line)
        
        if headers_to_remove or footers_to_remove:
            logger.debug("Removed repeated headers/footers",
                        headers=len(headers_to_remove),
                        footers=len(footers_to_remove))
        
        return '\n'.join(filtered_lines)
    
    def _remove_page_numbers(self, text: str) -> str:
        """Remove standalone page numbers."""
        lines = text.split('\n')
        filtered_lines = []
        
        for line in lines:
            line_stripped = line.strip()
            
            # Skip lines that are just numbers
            if line_stripped.isdigit() and len(line_stripped) <= 4:
                continue
            
            # Skip lines like "Page 1", "- 5 -", etc.
            if re.match(r'^(Page\s+)?\d+(\s+of\s+\d+)?$', line_stripped, re.IGNORECASE):
                continue
            
            if re.match(r'^[-\s]*\d+[-\s]*$', line_stripped):
                continue
            
            filtered_lines.append(line)
        
        return '\n'.join(filtered_lines)
    
    def remove_special_characters(
        self,
        text: str,
        keep_punctuation: bool = True,
        keep_numbers: bool = True
    ) -> str:
        """Remove special characters from text."""
        if keep_punctuation and keep_numbers:
            # Remove only control characters
            text = ''.join(char for char in text if unicodedata.category(char)[0] != 'C' or char in '\n\t')
        else:
            allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ \n')
            
            if keep_punctuation:
                allowed.update('.,!?;:"\'-()[]{}')
            
            if keep_numbers:
                allowed.update('0123456789')
            
            text = ''.join(char for char in text if char in allowed)
        
        return text
    
    def extract_clean_sentences(self, text: str) -> List[str]:
        """Extract clean sentences from text."""
        if not text:
            return []
        
        # Split on sentence boundaries
        sentences = re.split(r'[.!?]+\s+', text)
        
        clean_sentences = []
        for sentence in sentences:
            sentence = sentence.strip()
            
            # Skip too short or too long
            if len(sentence) < 10 or len(sentence) > 1000:
                continue
            
            # Must contain at least some letters
            if sum(c.isalpha() for c in sentence) < 5:
                continue
            
            clean_sentences.append(sentence)
        
        return clean_sentences
    
    def merge_page_breaks(self, pages: List[str]) -> str:
        """Merge text from multiple pages, handling page breaks intelligently."""
        if not pages:
            return ""
        
        if len(pages) == 1:
            return pages[0]
        
        merged = []
        
        for i, page_text in enumerate(pages):
            if not page_text:
                continue
            
            # Clean page text
            page_text = page_text.strip()
            
            # Check if last sentence is incomplete (no ending punctuation)
            if i < len(pages) - 1 and page_text and not page_text[-1] in '.!?':
                # Might continue on next page - add without paragraph break
                merged.append(page_text)
            else:
                # Complete sentence - add paragraph break
                merged.append(page_text)
                if i < len(pages) - 1:
                    merged.append('\n\n')
        
        return ''.join(merged)


# Global text cleaner instance
text_cleaner = TextCleaner()
