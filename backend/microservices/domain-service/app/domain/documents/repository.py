from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def to_public(row) -> dict:
        m = row._mapping
        return {
            "id": str(m["id"]),
            "doc_id": m["qdrant_doc_id"] or str(m["id"]),
            "title": m["title"],
            "filename": m["filename"],
            "content_type": m["content_type"],
            "source_type": m["source_type"],
            "status": m["status"],
            "chunk_count": m["chunk_count"],
            "storage_bucket": m["storage_bucket"],
            "storage_key": m["storage_key"],
            "uploaded_by": str(m["uploaded_by"]) if m["uploaded_by"] else None,
            "uploaded_at": m["uploaded_at"].isoformat() if m["uploaded_at"] else None,
            "updated_at": m["updated_at"].isoformat() if m["updated_at"] else None,
            "error_message": m["error_message"],
        }

    async def create_uploaded(
        self,
        *,
        document_id: str,
        filename: str,
        title: str,
        content_type: str,
        bucket: str,
        storage_key: str,
        source_type: str,
        uploaded_by: str,
    ) -> None:
        await self._session.execute(
            text(
                """
                INSERT INTO documents (
                    id, filename, title, content_type, storage_bucket, storage_key,
                    source_type, status, uploaded_by, uploaded_at, updated_at
                )
                VALUES (
                    :id, :filename, :title, :content_type, :bucket, :storage_key,
                    :source_type, 'uploaded', :uploaded_by, NOW(), NOW()
                )
                """
            ),
            {
                "id": document_id,
                "filename": filename,
                "title": title,
                "content_type": content_type,
                "bucket": bucket,
                "storage_key": storage_key,
                "source_type": source_type,
                "uploaded_by": uploaded_by,
            },
        )
        await self._session.commit()

    async def mark_processing(self, document_id: str) -> None:
        await self._session.execute(
            text("UPDATE documents SET status = 'processing', updated_at = NOW() WHERE id = :id"),
            {"id": document_id},
        )
        await self._session.commit()

    async def find_for_processing(self, document_id: str):
        return (
            await self._session.execute(
                text(
                    """
                    SELECT id, filename, title, content_type, storage_bucket, storage_key,
                           qdrant_doc_id, source_type, status, chunk_count, error_message,
                           uploaded_by, uploaded_at, updated_at
                    FROM documents
                    WHERE status <> 'deleted'
                      AND id::text = :id
                    LIMIT 1
                    """
                ),
                {"id": document_id},
            )
        ).first()

    async def find_active_duplicates(self, *, document_id: str, qdrant_doc_id: str) -> list:
        return (
            await self._session.execute(
                text(
                    """
                    SELECT id, storage_key
                    FROM documents
                    WHERE status <> 'deleted'
                      AND qdrant_doc_id = :qdrant_doc_id
                      AND id <> :id
                    """
                ),
                {"id": document_id, "qdrant_doc_id": qdrant_doc_id},
            )
        ).all()

    async def mark_duplicates_deleted(self, *, document_id: str, qdrant_doc_id: str) -> None:
        await self._session.execute(
            text(
                """
                UPDATE documents
                SET status = 'deleted', deleted_at = NOW(), updated_at = NOW()
                WHERE status <> 'deleted'
                  AND qdrant_doc_id = :qdrant_doc_id
                  AND id <> :id
                """
            ),
            {"id": document_id, "qdrant_doc_id": qdrant_doc_id},
        )

    async def mark_ready(
        self,
        *,
        document_id: str,
        qdrant_doc_id: str,
        chunk_count: int,
        title: str,
    ) -> None:
        await self._session.execute(
            text(
                """
                UPDATE documents
                SET status = 'ready',
                    qdrant_doc_id = :qdrant_doc_id,
                    chunk_count = :chunk_count,
                    title = :title,
                    error_message = NULL,
                    updated_at = NOW()
                WHERE id = :id
                """
            ),
            {
                "id": document_id,
                "qdrant_doc_id": qdrant_doc_id,
                "chunk_count": chunk_count,
                "title": title,
            },
        )
        await self._session.commit()

    async def mark_failed(self, *, document_id: str, error: str) -> None:
        await self._session.execute(
            text(
                """
                UPDATE documents
                SET status = 'failed', error_message = :error, updated_at = NOW()
                WHERE id = :id
                """
            ),
            {"id": document_id, "error": error[:1000]},
        )
        await self._session.commit()

    async def list_active(self) -> list[dict]:
        rows = (
            await self._session.execute(
                text(
                    """
                    SELECT id, filename, title, content_type, storage_bucket, storage_key,
                           qdrant_doc_id, source_type, status, chunk_count, error_message,
                           uploaded_by, uploaded_at, updated_at
                    FROM documents
                    WHERE status <> 'deleted'
                    ORDER BY updated_at DESC
                    """
                )
            )
        ).all()
        return [self.to_public(row) for row in rows]

    async def find_active_by_id_or_qdrant_doc_id(self, doc_id: str):
        row = (
            await self._session.execute(
                text(
                    """
                    SELECT id, storage_key, qdrant_doc_id
                    FROM documents
                    WHERE status <> 'deleted'
                      AND id::text = :doc_id
                    LIMIT 1
                    """
                ),
                {"doc_id": doc_id},
            )
        ).first()
        if row:
            return row
        return (
            await self._session.execute(
                text(
                    """
                    SELECT id, storage_key, qdrant_doc_id
                    FROM documents
                    WHERE status <> 'deleted'
                      AND qdrant_doc_id = :doc_id
                    LIMIT 1
                    """
                ),
                {"doc_id": doc_id},
            )
        ).first()

    async def mark_deleted(self, document_id: str) -> None:
        await self._session.execute(
            text(
                """
                UPDATE documents
                SET status = 'deleted', deleted_at = NOW(), updated_at = NOW()
                WHERE id = :id
                """
            ),
            {"id": document_id},
        )
        await self._session.commit()
