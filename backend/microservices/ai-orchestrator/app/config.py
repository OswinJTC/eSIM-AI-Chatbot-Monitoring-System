from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Chat LLM. Groq exposes an OpenAI-compatible chat API.
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""
    llm_model: str = "openai/gpt-oss-20b"

    # Embeddings. Voyage AI is the cloud embedding provider for this project.
    embedding_model: str = "voyage-3.5-lite"
    embedding_output_dimension: Optional[int] = None
    voyage_base_url: str = "https://api.voyageai.com/v1"
    voyage_api_key: Optional[str] = None
    # Cap concurrent Voyage calls and retry on 429/5xx so that bulk ingestion
    # (e.g. uploading many KB files at once) does not trip provider rate limits.
    embedding_max_concurrency: int = 2
    embedding_max_retries: int = 5
    embedding_retry_base_delay: float = 1.0

    # Qdrant Cloud
    qdrant_url: str = ""
    qdrant_api_key: Optional[str] = None
    qdrant_collection: str = "esim_docs"
    embedding_dim: int = 1024

    # Kafka
    kafka_bootstrap: str = "kafka:9092"
    kafka_topic_chat_trace: str = "chat_trace"

    # Internal services
    tool_service_grpc_target: str = "tool-service:50051"
    gmail_mcp_enabled: bool = True
    gmail_mcp_url: str = "http://gmail-mcp-server:8010/mcp/"

    # Postgres (read-only user metadata for analytics UI)
    database_url: str = "postgresql+asyncpg://esim:esim_dev_pw@postgres:5432/esim"

    # ClickHouse (for /metrics/summary)
    clickhouse_host: str = "clickhouse"
    clickhouse_port: int = 8123
    clickhouse_db: str = "ai_observability"
    clickhouse_user: str = "default"
    clickhouse_password: str = ""

    # Retrieval
    retrieval_top_k: int = 4
    retrieval_min_score: float = 0.3

    # RAG context budgeting. These are pre-call estimates used to keep prompt
    # cost/latency predictable before the provider returns actual usage.
    rag_prompt_token_budget: int = 3200
    rag_chunk_token_budget: int = 2200
    rag_history_token_budget: int = 700
    rag_min_chunk_tokens: int = 120

    # General chat memory budgeting. The gateway may send more historical
    # messages than this layer uses; the final prompt is selected here.
    chat_memory_prompt_token_budget: int = 1800
    chat_memory_history_token_budget: int = 1200
    chat_memory_min_message_tokens: int = 80


settings = Settings()
