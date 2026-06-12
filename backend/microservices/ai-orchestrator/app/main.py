import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .clients.llm import OpenAICompatibleLLMClient
from .config import settings
from .repositories import qdrant_repository
from .kafka_producer import get_producer, stop_producer
from .controllers import ingest, kairo, metrics, orchestrate
from .services.orchestration_service import OrchestrationService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    llm_client = OpenAICompatibleLLMClient(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        default_model=settings.llm_model,
        provider="groq",
    )
    app.state.llm_client = llm_client
    app.state.orchestration_service = OrchestrationService(llm_client=llm_client)
    try:
        await qdrant_repository.ensure_collection()
    except Exception as e:
        log.warning("qdrant init failed (will retry on demand): %s", e)
    try:
        await get_producer()
    except Exception as e:
        log.warning("kafka producer init failed: %s", e)
    yield
    await stop_producer()


app = FastAPI(title="eSIM AI Orchestrator", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


app.include_router(orchestrate.router)
app.include_router(ingest.router)
app.include_router(metrics.router)
app.include_router(kairo.router)
