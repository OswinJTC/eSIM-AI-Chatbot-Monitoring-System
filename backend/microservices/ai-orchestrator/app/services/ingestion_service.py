from fastapi import HTTPException, status

from ..repositories import qdrant_repository
from .rag_ingestion_service import ingest_file


class IngestionService:
    async def ingest(self, filename: str, content: bytes, content_type: str | None) -> dict:
        if not content:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty file")
        return await ingest_file(filename or "untitled", content, content_type)

    async def list_documents(self) -> dict:
        await qdrant_repository.ensure_collection()
        return {"documents": await qdrant_repository.list_documents()}

    async def delete_document(self, doc_id: str) -> dict:
        deleted = await qdrant_repository.delete_document(doc_id)
        return {"status": "ok", "deleted": deleted, "doc_id": doc_id}
