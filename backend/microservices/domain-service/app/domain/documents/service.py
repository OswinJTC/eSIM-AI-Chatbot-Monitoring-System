import logging
import uuid
from pathlib import PurePath

from fastapi import HTTPException, status

from ...celery_app import celery_app
from ...clients.ai_orchestrator import AiOrchestratorClient
from ...config import Settings, settings
from ...storage import delete_document as delete_stored_document
from ...storage import get_document_body
from ...storage import put_document
from .repository import DocumentRepository

logger = logging.getLogger(__name__)


class KbDocumentService:
    def __init__(
        self,
        *,
        repo: DocumentRepository,
        orchestrator: AiOrchestratorClient | None = None,
        app_settings: Settings = settings,
    ) -> None:
        self._repo = repo
        self._orchestrator = orchestrator or AiOrchestratorClient(app_settings.ai_orchestrator_url)
        self._settings = app_settings

    async def upload(
        self,
        *,
        filename: str | None,
        content: bytes,
        content_type: str | None,
        uploaded_by: str,
    ) -> dict:
        if not content:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty file")

        safe_filename = self._safe_filename(filename)
        safe_content_type = content_type or "application/octet-stream"
        document_id = str(uuid.uuid4())
        storage_key = f"documents/{document_id}/{safe_filename}"

        await self._repo.create_uploaded(
            document_id=document_id,
            filename=safe_filename,
            title=safe_filename,
            content_type=safe_content_type,
            bucket=self._settings.object_storage_bucket,
            storage_key=storage_key,
            source_type=self._source_type(safe_filename, safe_content_type),
            uploaded_by=uploaded_by,
        )

        try:
            put_document(storage_key, content, safe_content_type)
            celery_app.send_task("domain.process_kb_document", args=[document_id])
            logger.info(
                "kb document upload queued document_id=%s filename=%s storage_key=%s content_type=%s bytes=%s uploaded_by=%s",
                document_id,
                safe_filename,
                storage_key,
                safe_content_type,
                len(content),
                uploaded_by,
            )
            return {
                "status": "queued",
                "id": document_id,
                "doc_id": document_id,
                "chunks": 0,
                "title": safe_filename,
                "storage_bucket": self._settings.object_storage_bucket,
                "storage_key": storage_key,
            }
        except Exception as e:
            self._delete_stored_document_best_effort(storage_key)
            await self._repo.mark_failed(document_id=document_id, error=str(e))
            logger.exception(
                "kb document enqueue failed document_id=%s filename=%s storage_key=%s",
                document_id,
                safe_filename,
                storage_key,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"document enqueue failed: {e}",
            ) from e

    async def process_ingest(self, document_id: str) -> None:
        logger.info("kb ingest job started document_id=%s", document_id)
        row = await self._repo.find_for_processing(document_id)
        if row is None:
            raise RuntimeError(f"document not found: {document_id}")

        m = row._mapping
        if m["status"] == "ready":
            logger.info("kb ingest skipped document already ready document_id=%s", document_id)
            return
        if m["status"] == "deleted":
            logger.info("kb ingest skipped document deleted document_id=%s", document_id)
            return

        await self._repo.mark_processing(document_id)
        logger.info(
            "kb document marked processing document_id=%s filename=%s storage_key=%s",
            document_id,
            m["filename"],
            m["storage_key"],
        )
        try:
            content, stored_content_type = get_document_body(m["storage_key"])
            content_type = m["content_type"] or stored_content_type
            logger.info(
                "kb source object loaded document_id=%s filename=%s storage_key=%s content_type=%s bytes=%s",
                document_id,
                m["filename"],
                m["storage_key"],
                content_type,
                len(content),
            )
            logger.info(
                "kb ingest request started document_id=%s filename=%s",
                document_id,
                m["filename"],
            )
            ingest_result = await self._orchestrator.ingest_document(
                m["filename"],
                content,
                content_type,
            )
            if ingest_result.get("status") != "ok":
                raise RuntimeError(
                    ingest_result.get("reason")
                    or f"ingest status={ingest_result.get('status')}"
                )

            logger.info(
                "kb ingest completed document_id=%s qdrant_doc_id=%s chunks=%s title=%s",
                document_id,
                ingest_result["doc_id"],
                ingest_result.get("chunks", 0),
                ingest_result.get("title") or m["filename"],
            )
            await self._delete_duplicate_metadata(
                document_id=document_id,
                qdrant_doc_id=ingest_result["doc_id"],
            )
            await self._repo.mark_ready(
                document_id=document_id,
                qdrant_doc_id=ingest_result["doc_id"],
                chunk_count=ingest_result.get("chunks", 0),
                title=ingest_result.get("title") or m["filename"],
            )
            logger.info(
                "kb document marked ready document_id=%s qdrant_doc_id=%s chunks=%s",
                document_id,
                ingest_result["doc_id"],
                ingest_result.get("chunks", 0),
            )
        except Exception as e:
            await self._repo.mark_failed(document_id=document_id, error=str(e))
            logger.exception("kb ingest job failed document_id=%s", document_id)
            raise

    async def list_documents(self) -> dict:
        return {"documents": await self._repo.list_active()}

    async def delete(self, doc_id: str) -> dict:
        row = await self._repo.find_active_by_id_or_qdrant_doc_id(doc_id)
        if row:
            m = row._mapping
            if m["qdrant_doc_id"]:
                await self._orchestrator.delete_document(m["qdrant_doc_id"])
            self._delete_stored_document_best_effort(m["storage_key"])
            await self._repo.mark_deleted(str(m["id"]))
            return {"status": "ok", "deleted": "completed", "doc_id": doc_id}

        return await self._orchestrator.delete_document(doc_id)

    async def _delete_duplicate_metadata(self, *, document_id: str, qdrant_doc_id: str) -> None:
        duplicates = await self._repo.find_active_duplicates(
            document_id=document_id,
            qdrant_doc_id=qdrant_doc_id,
        )
        for old in duplicates:
            self._delete_stored_document_best_effort(old._mapping["storage_key"])
        if duplicates:
            await self._repo.mark_duplicates_deleted(
                document_id=document_id,
                qdrant_doc_id=qdrant_doc_id,
            )

    @staticmethod
    def _safe_filename(filename: str | None) -> str:
        name = PurePath(filename or "untitled").name.strip()
        return name or "untitled"

    @staticmethod
    def _source_type(filename: str, content_type: str) -> str:
        if content_type.endswith("pdf") or filename.lower().endswith(".pdf"):
            return "pdf"
        return "text"

    @staticmethod
    def _delete_stored_document_best_effort(storage_key: str) -> None:
        try:
            delete_stored_document(storage_key)
        except Exception:
            pass
