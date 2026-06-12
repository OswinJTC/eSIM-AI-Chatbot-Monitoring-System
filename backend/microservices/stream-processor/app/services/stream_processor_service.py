import asyncio
import json
import logging
import signal

from aiokafka import AIOKafkaConsumer

from ..repositories.clickhouse_repository import ClickHouseRepository
from .window_aggregator import WindowAggregator

log = logging.getLogger("stream-processor")


class StreamProcessorService:
    def __init__(
        self,
        *,
        kafka_bootstrap: str,
        kafka_topic: str,
        clickhouse: ClickHouseRepository,
        grace_seconds: int = 60,
    ) -> None:
        self._kafka_bootstrap = kafka_bootstrap
        self._kafka_topic = kafka_topic
        self._clickhouse = clickhouse
        self._aggregator = WindowAggregator(grace_seconds=grace_seconds)

    async def run(self) -> None:
        consumer = AIOKafkaConsumer(
            self._kafka_topic,
            bootstrap_servers=self._kafka_bootstrap,
            group_id="stream-processor",
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            auto_offset_reset="earliest",
            enable_auto_commit=True,
        )
        await consumer.start()
        log.info("subscribed to topic=%s", self._kafka_topic)

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set)

        try:
            while not stop.is_set():
                try:
                    msg = await asyncio.wait_for(consumer.getone(), timeout=1.0)
                except asyncio.TimeoutError:
                    msg = None
                if msg is not None:
                    event = msg.value
                    self._clickhouse.insert_event(event)
                    self._aggregator.observe(event)
                for bucket, window in self._aggregator.closed_windows():
                    await self._flush(bucket, window)
        finally:
            for bucket in sorted(self._aggregator.windows.keys()):
                await self._flush(bucket, self._aggregator.windows[bucket])
            await consumer.stop()

    async def _flush(self, bucket, window: dict) -> None:
        latency_p95, success_rate, strategies = self._clickhouse.insert_window_metrics(bucket, window)
        log.info(
            "flushed window=%s queries=%d p95=%dms tool_success=%.2f strategies=%s",
            bucket.isoformat(),
            window["query_count"],
            latency_p95,
            success_rate,
            strategies,
        )
