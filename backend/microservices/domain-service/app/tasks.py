import asyncio
import io
import logging
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError

from .celery_app import celery_app
from .db import SessionLocal, engine
from .domain.documents.repository import DocumentRepository
from .domain.documents.service import KbDocumentService
from .domain.users.repository import UserRepository
from .storage import delete_avatar, get_avatar, put_avatar

logger = logging.getLogger(__name__)


@celery_app.task(
    name="domain.process_kb_document",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_kb_document(self, document_id: str) -> None:
    asyncio.run(_process_kb_document(document_id))


async def _process_kb_document(document_id: str) -> None:
    try:
        async with SessionLocal() as session:
            service = KbDocumentService(repo=DocumentRepository(session))
            await service.process_ingest(document_id)
    finally:
        await engine.dispose()


@celery_app.task(name="domain.process_avatar_upload")
def process_avatar_upload(user_id: str, pending_storage_key: str, content_type: str) -> None:
    asyncio.run(_process_avatar_upload(user_id, pending_storage_key, content_type))


async def _process_avatar_upload(user_id: str, pending_storage_key: str, content_type: str) -> None:
    logger.info(
        "avatar job started user_id=%s pending_storage_key=%s content_type=%s",
        user_id,
        pending_storage_key,
        content_type,
    )
    try:
        async with SessionLocal() as session:
            users = UserRepository(session)
            if not await users.mark_avatar_processing(user_id, pending_storage_key):
                logger.info(
                    "avatar job skipped because pending key is stale user_id=%s pending_storage_key=%s",
                    user_id,
                    pending_storage_key,
                )
                return

            try:
                obj = get_avatar(pending_storage_key)
                raw = obj["Body"].read()
                logger.info(
                    "avatar temp object loaded user_id=%s pending_storage_key=%s bytes=%s",
                    user_id,
                    pending_storage_key,
                    len(raw),
                )
                processed = _normalise_avatar(raw)
                final_key = f"avatars/{user_id}/{uuid.uuid4()}.webp"
                put_avatar(final_key, processed, "image/webp")
                logger.info(
                    "avatar processed and stored user_id=%s final_storage_key=%s bytes=%s",
                    user_id,
                    final_key,
                    len(processed),
                )
                updated = await users.mark_avatar_ready(
                    user_id=user_id,
                    pending_storage_key=pending_storage_key,
                    final_storage_key=final_key,
                )
                if not updated:
                    delete_avatar(final_key)
                    logger.info(
                        "avatar final object deleted because pending key became stale user_id=%s final_storage_key=%s",
                        user_id,
                        final_key,
                    )
                delete_avatar(pending_storage_key)
                logger.info(
                    "avatar job completed user_id=%s pending_storage_key=%s",
                    user_id,
                    pending_storage_key,
                )
            except Exception as e:
                await users.mark_avatar_failed(
                    user_id=user_id,
                    pending_storage_key=pending_storage_key,
                    error=str(e),
                )
                _delete_avatar_best_effort(pending_storage_key)
                logger.exception(
                    "avatar job failed user_id=%s pending_storage_key=%s",
                    user_id,
                    pending_storage_key,
                )
                raise
    finally:
        await engine.dispose()


def _normalise_avatar(raw: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(raw)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            img.thumbnail((512, 512), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (512, 512), (245, 247, 250))
            offset = ((512 - img.width) // 2, (512 - img.height) // 2)
            canvas.paste(img, offset)
            out = io.BytesIO()
            canvas.save(out, format="WEBP", quality=85, method=6)
            return out.getvalue()
    except UnidentifiedImageError as e:
        raise ValueError("avatar file is not a valid image") from e


def _delete_avatar_best_effort(storage_key: str) -> None:
    try:
        delete_avatar(storage_key)
    except Exception:
        pass
