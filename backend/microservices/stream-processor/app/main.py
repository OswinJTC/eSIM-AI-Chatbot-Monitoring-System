"""Kafka -> ClickHouse stream processor entrypoint."""

import asyncio
import logging

from .services.stream_processor_factory import run

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


if __name__ == "__main__":
    asyncio.run(run())
