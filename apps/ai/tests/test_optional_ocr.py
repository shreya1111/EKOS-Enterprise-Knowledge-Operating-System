import importlib
import sys


def test_ocr_service_does_not_crash_when_paddleocr_missing(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == 'paddleocr':
            raise ImportError('No module named paddleocr')
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', fake_import)
    sys.modules.pop('ingestion.ocr.ocr_service', None)

    module = importlib.import_module('ingestion.ocr.ocr_service')
    service = module.OCRService()

    assert service.is_available() is False
    result = service.process_image('missing.png')
    assert result.text == ''
    assert result.confidence == 0.0
