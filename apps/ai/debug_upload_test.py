import asyncio
import io
import os
import sys

os.chdir(r'D:\claude testing\Enterprise Knowledge Operating System (EKOS)\apps\ai')
sys.path.insert(0, '.')

from fastapi import UploadFile
from models.database import SessionLocal
from services.document_service import document_service

async def main():
    org = 'cbdda3da-f2a9-4644-8e54-4e9a1b245dab'
    uid = 'ed699351-2148-47a4-81aa-826ea05f65c'
    data = open(r'D:\claude testing\Enterprise Knowledge Operating System (EKOS)\sample_evidence.pdf', 'rb').read()
    db = SessionLocal()
    try:
        file = UploadFile(filename='sample_evidence.pdf', file=io.BytesIO(data))
        doc = await document_service.upload_document(file, organization_id=org, user_id=uid, db=db)
        print('DOC_ID', doc.id)
        print('SAVED_PATH', doc.file_path)
        print('STATUS', str(doc.processing_status))
        print('FILE_EXISTS', os.path.exists(os.path.join(r'D:\claude testing\Enterprise Knowledge Operating System (EKOS)\apps\ai\storage', doc.file_path.replace('\\', os.sep))))
    finally:
        db.close()

asyncio.run(main())
