import asyncio
import io
import os
import sys
import time
import uuid
from pathlib import Path

import fitz

os.chdir(r'D:\claude testing\Enterprise Knowledge Operating System (EKOS)\apps\ai')
sys.path.insert(0, '.')

from fastapi import UploadFile
from models.database import SessionLocal
from models import Document, ProcessingJob
from services.document_service import document_service

async def main():
    org = 'cbdda3da-f2a9-4644-8e54-4e9a1b245dab'
    uid = 'ed699351-2148-47a4-81aa-826ea05f65c'
    root = Path(r'D:\claude testing\Enterprise Knowledge Operating System (EKOS)')
    filename = f'pipeline-check-{uuid.uuid4()}.pdf'
    path = root / filename

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        'EKOS verification pipeline test.\n'
        'This document should parse, chunk, embed, and index successfully.\n'
        'It is unique to validate the end-to-end flow.'
    )
    doc.save(path)
    doc.close()

    data = path.read_bytes()
    db = SessionLocal()
    try:
        file = UploadFile(filename=filename, file=io.BytesIO(data))
        doc_obj = await document_service.upload_document(file, organization_id=org, user_id=uid, db=db)
        print('DOC_ID', doc_obj.id)
        print('FILE_PATH', doc_obj.file_path)
        print('STATUS', str(doc_obj.processing_status))
        doc_id = doc_obj.id

        for i in range(20):
            time.sleep(5)
            db_exp = SessionLocal()
            doc_row = db_exp.query(Document).filter(Document.id == doc_id).first()
            job = db_exp.query(ProcessingJob).filter(ProcessingJob.document_id == doc_id).order_by(ProcessingJob.created_at.desc()).first()
            if doc_row is None:
                status = 'missing'
                progress = None
                message = None
                error = None
            else:
                status = str(doc_row.processing_status)
                progress = job.progress_percent if job else None
                message = job.progress_message if job else None
                error = doc_row.processing_error
            print(f'POLL_{i}: status={status} progress={progress} message={message} error={error}')
            db_exp.close()
            if doc_row and str(doc_row.processing_status) not in ('pending','processing','ocr_processing','parsing','chunking','embedding','indexing'):
                break
    finally:
        db.close()

asyncio.run(main())
