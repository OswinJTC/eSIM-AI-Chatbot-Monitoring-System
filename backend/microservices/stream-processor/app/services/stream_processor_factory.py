import os

from ..repositories.clickhouse_repository import ClickHouseRepository
from ..services.stream_processor_service import StreamProcessorService


def build_service() -> StreamProcessorService:
    clickhouse = ClickHouseRepository(
        host=os.getenv("CLICKHOUSE_HOST", "clickhouse"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        database=os.getenv("CLICKHOUSE_DB", "ai_observability"),
        username=os.getenv("CLICKHOUSE_USER", "default"),
        password=os.getenv("CLICKHOUSE_PASSWORD", ""),
    )
    return StreamProcessorService(
        kafka_bootstrap=os.getenv("KAFKA_BOOTSTRAP", "kafka:9092"),
        kafka_topic=os.getenv("KAFKA_TOPIC_CHAT_TRACE", "chat_trace"),
        clickhouse=clickhouse,
        grace_seconds=60,
    )


async def run() -> None:
    await build_service().run()
