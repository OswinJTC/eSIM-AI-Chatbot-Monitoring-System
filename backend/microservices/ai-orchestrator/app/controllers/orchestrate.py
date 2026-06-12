from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..dependencies import get_orchestration_service
from ..services.orchestration_service import OrchestrationService

router = APIRouter(tags=["orchestrate"])


class OrchestrateRequest(BaseModel):
    request_id: str
    user_id: str
    conversation_id: str
    message: str
    history: list[dict] = []   # [{role: "user"|"assistant", content: "..."}], oldest first


@router.post("/orchestrate/stream")
async def orchestrate_stream(
    body: OrchestrateRequest,
    service: OrchestrationService = Depends(get_orchestration_service),
) -> StreamingResponse:
    return StreamingResponse(
        service.stream(
            request_id=body.request_id,
            user_id=body.user_id,
            conversation_id=body.conversation_id,
            message=body.message,
            history=body.history,
        ),
        media_type="application/x-ndjson",
    )
