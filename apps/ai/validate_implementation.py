"""Validation script for Phase 2A implementation."""
import os
from pathlib import Path

def check_file_exists(file_path, description=""):
    """Check if file exists."""
    exists = Path(file_path).exists()
    status = "✅" if exists else "❌"
    print(f"{status} {description or file_path}")
    return exists

def validate_implementation():
    """Validate Phase 2A implementation."""
    print("=" * 60)
    print("PHASE 2A IMPLEMENTATION VALIDATION")
    print("=" * 60)
    
    all_files_exist = True
    
    # Parsers
    print("\n📄 PARSERS:")
    all_files_exist &= check_file_exists("ingestion/parsers/base_parser.py", "Base Parser")
    all_files_exist &= check_file_exists("ingestion/parsers/pdf_parser.py", "PDF Parser")
    all_files_exist &= check_file_exists("ingestion/parsers/docx_parser.py", "DOCX Parser")
    all_files_exist &= check_file_exists("ingestion/parsers/excel_parser.py", "Excel Parser")
    all_files_exist &= check_file_exists("ingestion/parsers/powerpoint_parser.py", "PowerPoint Parser")
    all_files_exist &= check_file_exists("ingestion/parsers/image_parser.py", "Image Parser")
    all_files_exist &= check_file_exists("ingestion/parsers/text_parser.py", "Text Parser")
    all_files_exist &= check_file_exists("ingestion/parsers/parser_factory.py", "Parser Factory")
    
    # OCR
    print("\n🔍 OCR:")
    all_files_exist &= check_file_exists("ingestion/ocr/ocr_service.py", "OCR Service")
    
    # Metadata
    print("\n📊 METADATA:")
    all_files_exist &= check_file_exists("ingestion/metadata/metadata_extractor.py", "Metadata Extractor")
    
    # Preprocessing
    print("\n🧹 PREPROCESSING:")
    all_files_exist &= check_file_exists("ingestion/preprocessing/text_cleaner.py", "Text Cleaner")
    
    # Workers
    print("\n⚙️ WORKERS:")
    all_files_exist &= check_file_exists("workers/celery_app.py", "Celery App")
    all_files_exist &= check_file_exists("workers/document_tasks.py", "Document Tasks")
    
    # Services
    print("\n🔧 SERVICES:")
    all_files_exist &= check_file_exists("services/document_service.py", "Document Service")
    all_files_exist &= check_file_exists("storage/storage_service.py", "Storage Service")
    
    # API
    print("\n🌐 API:")
    all_files_exist &= check_file_exists("api/main.py", "Main API")
    all_files_exist &= check_file_exists("api/dependencies.py", "Dependencies")
    all_files_exist &= check_file_exists("api/routes/documents.py", "Document Routes")
    
    # Models
    print("\n🗄️ MODELS:")
    all_files_exist &= check_file_exists("models/database.py", "Database")
    all_files_exist &= check_file_exists("models/document.py", "Document Models")
    all_files_exist &= check_file_exists("models/schemas.py", "Pydantic Schemas")
    
    # Utils
    print("\n🛠️ UTILS:")
    all_files_exist &= check_file_exists("utils/config.py", "Config")
    all_files_exist &= check_file_exists("utils/logger.py", "Logger")
    all_files_exist &= check_file_exists("utils/file_utils.py", "File Utils")
    
    # Tests
    print("\n🧪 TESTS:")
    all_files_exist &= check_file_exists("tests/test_parsers.py", "Parser Tests")
    all_files_exist &= check_file_exists("tests/test_text_cleaner.py", "Text Cleaner Tests")
    
    # Package Init Files
    print("\n📦 PACKAGE INIT FILES:")
    all_files_exist &= check_file_exists("ingestion/__init__.py", "ingestion/__init__.py")
    all_files_exist &= check_file_exists("ingestion/parsers/__init__.py", "parsers/__init__.py")
    all_files_exist &= check_file_exists("ingestion/ocr/__init__.py", "ocr/__init__.py")
    all_files_exist &= check_file_exists("ingestion/metadata/__init__.py", "metadata/__init__.py")
    all_files_exist &= check_file_exists("ingestion/preprocessing/__init__.py", "preprocessing/__init__.py")
    all_files_exist &= check_file_exists("workers/__init__.py", "workers/__init__.py")
    all_files_exist &= check_file_exists("tests/__init__.py", "tests/__init__.py")
    
    # Documentation
    print("\n📚 DOCUMENTATION:")
    check_file_exists("README.md", "README")
    check_file_exists("ARCHITECTURE.md", "Architecture Docs")
    check_file_exists("requirements.txt", "Requirements")
    
    # Count lines of code
    print("\n📈 CODE STATISTICS:")
    total_lines = 0
    file_count = 0
    
    for root, dirs, files in os.walk("."):
        # Skip venv, __pycache__, etc.
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ['__pycache__', 'venv', 'node_modules']]
        
        for file in files:
            if file.endswith('.py') and not file.startswith('__'):
                file_path = Path(root) / file
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        lines = len(f.readlines())
                        total_lines += lines
                        file_count += 1
                except:
                    pass
    
    print(f"   Total Python files: {file_count}")
    print(f"   Total lines of code: {total_lines:,}")
    
    # Summary
    print("\n" + "=" * 60)
    if all_files_exist:
        print("✅ PHASE 2A IMPLEMENTATION: COMPLETE")
        print("   All required files are present.")
    else:
        print("❌ PHASE 2A IMPLEMENTATION: INCOMPLETE")
        print("   Some required files are missing.")
    print("=" * 60)
    
    return all_files_exist

if __name__ == "__main__":
    validate_implementation()
