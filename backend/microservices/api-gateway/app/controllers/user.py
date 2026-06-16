from fastapi import APIRouter, Depends, UploadFile, status
from fastapi.responses import StreamingResponse

from ..auth import current_user
from ..clients.domain_service import DomainServiceClient
from ..config import settings
from ..models import UserPasswordUpdate, UserProfile, UserProfileUpdate

router = APIRouter(prefix="/user", tags=["user"])
domain = DomainServiceClient(settings.domain_service_url)


@router.get("/me", response_model=UserProfile)
async def me(user: dict = Depends(current_user)) -> UserProfile:
    return UserProfile.model_validate(await domain.get(f"/users/{user['sub']}/profile"))


@router.post("/me/avatar", response_model=UserProfile, status_code=status.HTTP_202_ACCEPTED)
async def upload_avatar(
    file: UploadFile,
    user: dict = Depends(current_user),
) -> UserProfile:
    return UserProfile.model_validate(
        await domain.upload_file(f"/users/{user['sub']}/avatar", file=file)
    )


@router.patch("/me", response_model=UserProfile)
async def update_me(
    body: UserProfileUpdate,
    user: dict = Depends(current_user),
) -> UserProfile:
    return UserProfile.model_validate(
        await domain.patch(f"/users/{user['sub']}/profile", json=body.model_dump(exclude_none=True))
    )


@router.patch("/me/password")
async def update_password(
    body: UserPasswordUpdate,
    user: dict = Depends(current_user),
) -> dict:
    return await domain.patch(f"/users/{user['sub']}/password", json=body.model_dump())


@router.get("/avatar/{user_id}")
async def avatar(user_id: str) -> StreamingResponse:
    response = await domain.stream(f"/users/{user_id}/avatar")
    return StreamingResponse(
        iter([response.content]),
        media_type=response.headers.get("content-type") or "application/octet-stream",
        headers={"Cache-Control": response.headers.get("cache-control", "no-cache")},
    )
