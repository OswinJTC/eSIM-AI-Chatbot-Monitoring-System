import logging
import uuid

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError

from ...auth import hash_password, verify_password
from ...celery_app import celery_app
from ...models import UserPasswordUpdate, UserProfile, UserProfileUpdate
from ...storage import delete_avatar
from ...storage import put_avatar
from .repository import UserRepository

logger = logging.getLogger(__name__)


class UserService:
    _ALLOWED_AVATAR_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
    _MAX_AVATAR_BYTES = 2 * 1024 * 1024

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def profile(self, user_id: str) -> UserProfile:
        row = await self._users.find_profile_by_id(user_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        return UserProfile(
            id=str(row.id),
            email=row.email,
            name=row.name,
            role=row.role,
            avatar_url=self._avatar_url(str(row.id), row.avatar_storage_key),
            avatar_upload_status=row.avatar_upload_status,
            avatar_error_message=row.avatar_error_message,
            created_at=row.created_at,
        )

    async def upload_avatar(self, user_id: str, file: UploadFile) -> UserProfile:
        content_type = (file.content_type or "").lower()
        ext = self._ALLOWED_AVATAR_TYPES.get(content_type)
        if not ext:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "avatar must be a JPEG, PNG, or WebP image",
            )

        content = await file.read()
        if not content:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "avatar file is empty")
        if len(content) > self._MAX_AVATAR_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "avatar must be <= 2MB")

        storage_key = f"avatars/{user_id}/pending/{uuid.uuid4()}.{ext}"
        try:
            put_avatar(storage_key, content, content_type)
            await self._users.queue_avatar_upload(user_id, storage_key)
            celery_app.send_task(
                "domain.process_avatar_upload",
                args=[user_id, storage_key, content_type],
            )
            logger.info(
                "avatar upload queued user_id=%s pending_storage_key=%s content_type=%s bytes=%s",
                user_id,
                storage_key,
                content_type,
                len(content),
            )
        except Exception as e:
            self._delete_avatar_best_effort(storage_key)
            await self._users.mark_avatar_failed(
                user_id=user_id,
                pending_storage_key=storage_key,
                error=str(e),
            )
            logger.exception(
                "avatar upload enqueue failed user_id=%s pending_storage_key=%s",
                user_id,
                storage_key,
            )
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                f"avatar enqueue failed: {e}",
            ) from e
        return await self.profile(user_id)

    async def update_profile(self, user_id: str, body: UserProfileUpdate) -> UserProfile:
        email = body.email.strip().lower() if body.email is not None else None
        name = body.name.strip() if body.name is not None else None
        if email == "":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "email cannot be empty")
        if name == "":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "name cannot be empty")
        try:
            await self._users.update_profile(user_id, email=email, name=name)
        except IntegrityError:
            await self._users.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, "email is already in use") from None
        return await self.profile(user_id)

    async def update_password(self, user_id: str, body: UserPasswordUpdate) -> dict:
        row = await self._users.find_auth_by_id(user_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        if not verify_password(body.current_password, row.password_hash):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "current password is incorrect")
        await self._users.update_password_hash(user_id, hash_password(body.new_password))
        return {"updated": True}

    @staticmethod
    def _avatar_url(user_id: str, storage_key: str | None) -> str | None:
        return f"/user/avatar/{user_id}" if storage_key else None

    @staticmethod
    def _delete_avatar_best_effort(storage_key: str) -> None:
        try:
            delete_avatar(storage_key)
        except Exception:
            pass
