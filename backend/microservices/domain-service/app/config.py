from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Postgres
    database_url: str = "postgresql+asyncpg://esim:esim_dev_pw@postgres:5432/esim"

    # Internal services
    ai_orchestrator_url: str = "http://ai-orchestrator:8001"
    tool_service_url: str = "http://tool-service:8002"

    # Object storage (S3-compatible; MinIO locally)
    object_storage_endpoint: str = "http://minio:9000"
    object_storage_access_key: str = "minioadmin"
    object_storage_secret_key: str = "minioadmin"
    object_storage_bucket: str = "kb-documents"
    object_storage_region: str = "us-east-1"

    # Background jobs
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"


settings = Settings()
