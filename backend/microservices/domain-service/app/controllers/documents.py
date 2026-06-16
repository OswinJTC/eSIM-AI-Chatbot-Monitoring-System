from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..domain.documents.repository import DocumentRepository
from ..domain.documents.service import KbDocumentService

router = APIRouter(prefix="/documents", tags=["internal-documents"])


def _service(session: AsyncSession) -> KbDocumentService:
    return KbDocumentService(repo=DocumentRepository(session))


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    uploaded_by: str = Form(...),
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return await _service(session).upload(
        filename=file.filename,
        content=await file.read(),
        content_type=file.content_type,
        uploaded_by=uploaded_by,
    )


@router.get("")
async def list_documents(session: AsyncSession = Depends(get_session)) -> dict:
    return await _service(session).list_documents()


@router.delete("/{doc_id:path}")
async def delete_document(doc_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    return await _service(session).delete(doc_id)
