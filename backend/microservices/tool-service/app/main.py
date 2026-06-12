import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .controllers import tools_controller
from .grpc_server import start_grpc_server
from .services.tool_execution_service import ToolExecutionService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("loaded %d tools", ToolExecutionService.tool_count())
    grpc_server = await start_grpc_server()
    yield
    await grpc_server.stop(grace=5)


app = FastAPI(title="eSIM Tool Service", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


app.include_router(tools_controller.router)
