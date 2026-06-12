from fastapi import APIRouter

from ..models import LoginRequest, LoginResponse
from ..services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest) -> LoginResponse:
    return await AuthService().login(body)
