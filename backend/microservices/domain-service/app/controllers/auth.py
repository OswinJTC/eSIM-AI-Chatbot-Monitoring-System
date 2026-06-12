from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import verify_password
from ..db import get_session
from ..domain.users.repository import UserRepository
from ..models import LoginRequest

router = APIRouter(prefix="/auth", tags=["internal-auth"])


@router.post("/verify")
async def verify_login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    row = await UserRepository(session).find_auth_by_email(body.email)
    if row is None or not verify_password(body.password, row.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
    return {"user_id": str(row.id), "role": row.role}

