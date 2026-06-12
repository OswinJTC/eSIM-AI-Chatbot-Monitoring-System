from ..clients.ai_orchestrator import AiOrchestratorClient
from ..config import settings


class AdminService:
    def __init__(self, orchestrator: AiOrchestratorClient | None = None) -> None:
        self._orchestrator = orchestrator or AiOrchestratorClient(settings.ai_orchestrator_url)

    async def metrics(self) -> dict:
        return await self._orchestrator.metrics_summary()
