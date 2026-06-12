from ..auth import create_token
from ..clients.domain_service import DomainServiceClient
from ..config import settings
from ..models import LoginRequest, LoginResponse


class AuthService:
    def __init__(self, domain: DomainServiceClient | None = None) -> None:
        self._domain = domain or DomainServiceClient(settings.domain_service_url)

    async def login(self, body: LoginRequest) -> LoginResponse:
        verified = await self._domain.post("/auth/verify", json=body.model_dump())
        token = create_token(sub=verified["user_id"], role=verified["role"])
        return LoginResponse(
            access_token=token,
            user_id=verified["user_id"],
            role=verified["role"],
        )
