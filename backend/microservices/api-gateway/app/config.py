from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Postgres
    database_url: str = "postgresql+asyncpg://esim:esim_dev_pw@postgres:5432/esim"

    # Redis
    redis_url: str = "redis://redis:6379/0"

    # Kafka
    kafka_bootstrap: str = "kafka:9092"
    kafka_topic_chat_trace: str = "chat_trace"

    # JWT
    jwt_secret: str = "change-me-in-production"
    jwt_alg: str = "HS256"
    jwt_exp_hours: int = 24

    # Internal services
    ai_orchestrator_url: str = "http://ai-orchestrator:8001"
    domain_service_url: str = "http://domain-service:8003"

    # Rate limit (per user per minute on /chat)
    rate_limit_chat_per_min: int = 30


settings = Settings()
