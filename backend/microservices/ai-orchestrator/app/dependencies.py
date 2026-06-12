from fastapi import Request

from .clients.llm import OpenAICompatibleLLMClient
from .services.orchestration_service import OrchestrationService


def get_llm_client(request: Request) -> OpenAICompatibleLLMClient:
    return request.app.state.llm_client


def get_orchestration_service(request: Request) -> OrchestrationService:
    return request.app.state.orchestration_service
