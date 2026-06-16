from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import text

from .config import settings

engine = create_async_engine(settings.database_url, echo=False, future=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


async def ensure_document_tables() -> None:
    """Create production-like document metadata tables for existing local volumes."""
    async with engine.begin() as conn:
        await conn.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_storage_key TEXT")
        )
        await conn.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_pending_storage_key TEXT")
        )
        await conn.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_upload_status TEXT DEFAULT 'ready'")
        )
        await conn.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_error_message TEXT")
        )
        await conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS esim_products (
                    id             UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    country        TEXT NOT NULL,
                    plan_name      TEXT NOT NULL,
                    data_limit_mb  INTEGER NOT NULL,
                    duration_days  INTEGER NOT NULL,
                    price          NUMERIC(10, 2) NOT NULL,
                    currency       TEXT NOT NULL DEFAULT 'USD',
                    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS idx_esim_products_country ON esim_products(country)")
        )
        await conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id             UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    filename       TEXT NOT NULL,
                    title          TEXT NOT NULL,
                    content_type   TEXT NOT NULL DEFAULT 'application/octet-stream',
                    storage_bucket TEXT NOT NULL,
                    storage_key    TEXT NOT NULL,
                    qdrant_doc_id  TEXT,
                    source_type    TEXT,
                    status         TEXT NOT NULL DEFAULT 'uploaded'
                                   CHECK (status IN ('uploaded','processing','ready','failed','deleted')),
                    chunk_count    INTEGER NOT NULL DEFAULT 0,
                    error_message  TEXT,
                    uploaded_by    UUID REFERENCES users(id) ON DELETE SET NULL,
                    uploaded_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    deleted_at     TIMESTAMPTZ
                )
                """
            )
        )
        await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status)"))
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS idx_documents_qdrant_doc_id ON documents(qdrant_doc_id)")
        )
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS idx_documents_uploaded_by ON documents(uploaded_by)")
        )
