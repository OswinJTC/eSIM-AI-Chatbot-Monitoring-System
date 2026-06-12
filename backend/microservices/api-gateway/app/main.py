import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .kafka_producer import get_producer, stop_producer
from .controllers import (
    admin,
    admin_data,
    auth,
    chat,
    conversations,
    esim,
    kairo,
    marketplace,
    orders,
    support,
    user,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await get_producer()
    except Exception as e:  # pragma: no cover
        logging.getLogger(__name__).warning("kafka producer start failed: %s", e)
    yield
    await stop_producer()


app = FastAPI(title="eSIM AI API Gateway", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# API governance and BFF adapters.
app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(kairo.router)

# Thin facades over internal tool/domain capabilities used by the demo UI.
app.include_router(user.router)
app.include_router(esim.router)
app.include_router(orders.router)
app.include_router(marketplace.router)
app.include_router(support.router)
app.include_router(admin.router)
app.include_router(admin_data.router)
