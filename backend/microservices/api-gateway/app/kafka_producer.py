"""Kafka chat-trace emitter — class-based, single producer per process.

Usage:

    from .kafka_producer import emitter
    await emitter.start()                # at app lifespan startup
    await emitter.emit("query_received", payload, request_id=..., user_id=...)
    await emitter.stop()                 # at shutdown
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from aiokafka import AIOKafkaProducer

from .config import settings

log = logging.getLogger(__name__)


class KafkaEventEmitter:
    """One AIOKafkaProducer per process, lazily started, best-effort emit."""

    def __init__(self, bootstrap: str, topic: str) -> None:
        self._bootstrap = bootstrap
        self._topic = topic
        self._producer: Optional[AIOKafkaProducer] = None

    async def start(self) -> AIOKafkaProducer:
        if self._producer is None:
            self._producer = AIOKafkaProducer(
                bootstrap_servers=self._bootstrap,
                key_serializer=lambda k: k.encode("utf-8"),
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            )
            await self._producer.start()
        return self._producer

    async def stop(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None

    async def emit(
        self,
        event_type: str,
        payload: dict[str, Any],
        request_id: str,
        user_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> None:
        """Emit a chat-trace event. Never blocks the request path on failure."""
        event = {
            "event_id": str(uuid.uuid4()),
            "event_type": event_type,
            "request_id": request_id,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "payload": payload,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "schema_version": 1,
        }
        try:
            producer = await self.start()
            await producer.send_and_wait(self._topic, key=request_id, value=event)
        except Exception as e:  # pragma: no cover - best effort
            log.warning("kafka emit failed event_type=%s err=%s", event_type, e)


# Singleton emitter used across this service.
emitter = KafkaEventEmitter(settings.kafka_bootstrap, settings.kafka_topic_chat_trace)


# ---------------------------------------------------------------- shims ---
# Backwards-compatible function-style API so existing callers (routes, skills)
# keep working without churn.

async def get_producer() -> AIOKafkaProducer:
    return await emitter.start()


async def stop_producer() -> None:
    await emitter.stop()


async def emit_event(
    event_type: str,
    payload: dict[str, Any],
    request_id: str,
    user_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
) -> None:
    await emitter.emit(
        event_type, payload,
        request_id=request_id, user_id=user_id, conversation_id=conversation_id,
    )
