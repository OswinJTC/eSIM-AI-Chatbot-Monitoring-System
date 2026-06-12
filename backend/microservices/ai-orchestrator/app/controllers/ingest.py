from fastapi import APIRouter, File, UploadFile

from ..services.ingestion_service import IngestionService

router = APIRouter(prefix="/ingest", tags=["ingest"])
service = IngestionService()


@router.post("")
async def ingest(file: UploadFile = File(...)) -> dict:
    content = await file.read()
    return await service.ingest(file.filename or "untitled", content, file.content_type)


@router.get("/documents")
async def list_docs() -> dict:
    return await service.list_documents()


@router.delete("/documents/{doc_id:path}")
async def delete_doc(doc_id: str) -> dict:
    return await service.delete_document(doc_id)
