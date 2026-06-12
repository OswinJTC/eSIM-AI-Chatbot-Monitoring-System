import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .controllers import admin_data, auth, documents, esim, marketplace, orders, support, users
from .db import ensure_document_tables
from .storage import ensure_bucket

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await ensure_document_tables()
    except Exception as e:  # pragma: no cover
        logging.getLogger(__name__).warning("domain table init failed: %s", e)
    try:
        ensure_bucket()
    except Exception as e:  # pragma: no cover
        logging.getLogger(__name__).warning("object storage init failed: %s", e)
    yield


app = FastAPI(title="eSIM Domain Service", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(marketplace.router)
app.include_router(documents.router)
app.include_router(admin_data.router)
app.include_router(support.router)
app.include_router(orders.router)
app.include_router(esim.router)
