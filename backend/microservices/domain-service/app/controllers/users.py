from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..domain.users.repository import UserRepository
from ..domain.users.service import UserService
from ..models import UserPasswordUpdate, UserProfile, UserProfileUpdate
from ..storage import get_avatar

router = APIRouter(prefix="/users", tags=["internal-users"])


def _service(session: AsyncSession) -> UserService:
    return UserService(UserRepository(session))


@router.get("/{user_id}/profile", response_model=UserProfile)
async def profile(user_id: str, session: AsyncSession = Depends(get_session)) -> UserProfile:
    return await _service(session).profile(user_id)


@router.patch("/{user_id}/profile", response_model=UserProfile)
async def update_profile(
    user_id: str,
    body: UserProfileUpdate,
    session: AsyncSession = Depends(get_session),
) -> UserProfile:
    return await _service(session).update_profile(user_id, body)


@router.patch("/{user_id}/password")
async def update_password(
    user_id: str,
    body: UserPasswordUpdate,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return await _service(session).update_password(user_id, body)


@router.post("/{user_id}/avatar", response_model=UserProfile, status_code=status.HTTP_202_ACCEPTED)
async def upload_avatar(
    user_id: str,
    file: UploadFile,
    session: AsyncSession = Depends(get_session),
) -> UserProfile:
    return await _service(session).upload_avatar(user_id, file)


@router.get("/{user_id}/avatar")
async def avatar(user_id: str, session: AsyncSession = Depends(get_session)) -> StreamingResponse:
    key = await UserRepository(session).find_avatar_key(user_id)
    if not key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "avatar not found")
    try:
        obj = get_avatar(key)
    except ClientError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "avatar not found") from None
    return StreamingResponse(
        obj["Body"],
        media_type=obj.get("ContentType") or "application/octet-stream",
        headers={"Cache-Control": "no-cache"},
    )
