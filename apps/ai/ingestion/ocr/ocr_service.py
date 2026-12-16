"""OCR service using PaddleOCR when available."""
from typing import List, Dict, Any, Optional, Tuple
import time

from PIL import Image
import numpy as np

from utils import logger, settings

try:
    from paddleocr import PaddleOCR
except Exception:  # pragma: no cover - optional dependency
    PaddleOCR = None


class OCRResult:
    """OCR result for a single image/page."""
    
    def __init__(self):
        self.text: str = ""
        self.confidence: float = 0.0
        self.blocks: List[Dict[str, Any]] = []
        self.language: str = "en"
        self.rotation: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "text": self.text,
            "confidence": self.confidence,
            "blocks": self.blocks,
            "language": self.language,
            "rotation": self.rotation
        }


class OCRService:
    """Service for OCR processing using PaddleOCR."""

    def __init__(self):
        self.ocr_engine = None
        self._available = False
        self._initialize_engine()

    def is_available(self) -> bool:
        return self._available and self.ocr_engine is not None

    def _initialize_engine(self):
        """Initialize PaddleOCR engine when the optional dependency is present."""
        if PaddleOCR is None:
            logger.warning("PaddleOCR is not installed; OCR is disabled")
            self._available = False
            return

        try:
            self.ocr_engine = PaddleOCR(
                use_angle_cls=True,
                lang=settings.ocr_language,
                use_gpu=settings.ocr_use_gpu,
            )
            self._available = True
            logger.info("PaddleOCR engine initialized",
                       language=settings.ocr_language,
                       gpu=settings.ocr_use_gpu)
        except Exception as e:
            self.ocr_engine = None
            self._available = False
            logger.error("Failed to initialize OCR engine", error=str(e))

    def process_image(self, image_path: str) -> OCRResult:
        """Process a single image with OCR."""
        if not self.is_available():
            logger.warning("OCR requested but PaddleOCR is unavailable", image=image_path)
            return OCRResult()

        start_time = time.time()

        try:
            # Run OCR
            ocr_results = self.ocr_engine.ocr(image_path, cls=True)
            
            if not ocr_results or not ocr_results[0]:
                logger.warning("No OCR results found", image=image_path)
                return OCRResult()
            
            result = OCRResult()
            
            # Extract text and confidence
            text_blocks = []
            confidences = []
            blocks = []
            
            for line in ocr_results[0]:
                if line:
                    bbox, (text, confidence) = line
                    text_blocks.append(text)
                    confidences.append(confidence)
                    
                    blocks.append({
                        "bbox": bbox,
                        "text": text,
                        "confidence": confidence
                    })
            
            result.text = '\n'.join(text_blocks)
            result.confidence = sum(confidences) / len(confidences) if confidences else 0.0
            result.blocks = blocks
            result.language = settings.ocr_language
            
            processing_time = time.time() - start_time
            
            logger.info("OCR completed",
                       image=image_path,
                       confidence=f"{result.confidence:.2f}",
                       time=f"{processing_time:.2f}s")
            
            return result
            
        except Exception as e:
            logger.error("OCR processing failed", error=str(e), image=image_path)
            raise
    
    def process_pdf_page(self, pdf_path: str, page_num: int, dpi: int = 300) -> OCRResult:
        """Process a PDF page with OCR."""
        import fitz
        import io
        
        try:
            # Open PDF
            doc = fitz.open(pdf_path)
            page = doc[page_num]
            
            # Convert page to image
            mat = fitz.Matrix(dpi/72, dpi/72)
            pix = page.get_pixmap(matrix=mat)
            
            # Convert to PIL Image
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data))
            
            # Save temporarily
            import tempfile
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                img.save(tmp.name)
                tmp_path = tmp.name
            
            # Process with OCR
            result = self.process_image(tmp_path)
            
            # Cleanup
            import os
            os.unlink(tmp_path)
            
            doc.close()
            
            return result
            
        except Exception as e:
            logger.error("PDF page OCR failed", error=str(e), page=page_num)
            raise
    
    def process_pdf(self, pdf_path: str, page_range: Optional[Tuple[int, int]] = None) -> List[OCRResult]:
        """Process entire PDF or page range with OCR."""
        import fitz
        
        try:
            doc = fitz.open(pdf_path)
            total_pages = len(doc)
            doc.close()
            
            # Determine page range
            if page_range:
                start, end = page_range
                start = max(0, start)
                end = min(total_pages, end)
            else:
                start, end = 0, total_pages
            
            logger.info(f"Processing PDF with OCR",
                       pdf=pdf_path,
                       pages=f"{start}-{end}",
                       total=total_pages)
            
            # Process each page
            results = []
            for page_num in range(start, end):
                result = self.process_pdf_page(pdf_path, page_num)
                results.append(result)
            
            return results
            
        except Exception as e:
            logger.error("PDF OCR failed", error=str(e), pdf=pdf_path)
            raise
    
    def detect_rotation(self, image_path: str) -> int:
        """Detect image rotation angle."""
        try:
            result = self.process_image(image_path)
            
            # PaddleOCR returns rotation in its results
            # For now, return 0 (future enhancement)
            return 0
            
        except Exception as e:
            logger.warning("Rotation detection failed", error=str(e))
            return 0
    
    def detect_language(self, text: str) -> str:
        """Detect text language."""
        try:
            from langdetect import detect
            lang = detect(text)
            return lang
        except:
            return "unknown"
    
    def is_scanned_pdf(self, pdf_path: str) -> bool:
        """Check if PDF is scanned (needs OCR)."""
        import fitz
        
        try:
            doc = fitz.open(pdf_path)
            
            # Check first few pages for text
            pages_to_check = min(3, len(doc))
            total_text = ""
            
            for page_num in range(pages_to_check):
                page = doc[page_num]
                total_text += page.get_text()
            
            doc.close()
            
            # If very little text, likely scanned
            word_count = len(total_text.split())
            words_per_page = word_count / pages_to_check if pages_to_check > 0 else 0
            
            is_scanned = words_per_page < 50
            
            logger.info("Scanned PDF detection",
                       pdf=pdf_path,
                       words_per_page=words_per_page,
                       is_scanned=is_scanned)
            
            return is_scanned
            
        except Exception as e:
            logger.error("Scanned detection failed", error=str(e))
            return False


# Global OCR service instance
ocr_service = OCRService()
