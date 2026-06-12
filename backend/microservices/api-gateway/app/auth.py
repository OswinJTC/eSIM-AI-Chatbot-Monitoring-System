from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from .config import settings

security = HTTPBearer(auto_error=False)

LEGACY_USER_IDS = {
    "11111111-1111-1111-1111-111111111111": "7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a",
    "22222222-2222-2222-2222-222222222222": "2d2bfb85-4e45-4c89-9283-599c7e67d9be",
    "33333333-3333-3333-3333-333333333333": "b9703f51-9f67-478e-8d75-3f57f278dc01",
}


def create_token(sub: str, role: str = "user") -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=settings.jwt_exp_hours)
    payload = {"sub": sub, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_alg)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_alg])
    except JWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from e
    if payload.get("sub") in LEGACY_USER_IDS:
        payload["sub"] = LEGACY_USER_IDS[payload["sub"]]
    return payload


async def current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> dict:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    return decode_token(creds.credentials)


async def require_admin(user: dict = Depends(current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin required")
    return user
