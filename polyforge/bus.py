"""Shared event bus for inter-agent communication."""
import asyncio
from typing import Any, Dict
from collections import defaultdict


class EventBus:
    """Async pub/sub bus for agent coordination."""

    def __init__(self):
        self._queues: Dict[str, asyncio.Queue] = defaultdict(asyncio.Queue)

    async def publish(self, topic: str, message: Dict[str, Any]) -> None:
        await self._queues[topic].put(message)

    async def subscribe(self, topic: str) -> Dict[str, Any]:
        return await self._queues[topic].get()

    def queue_size(self, topic: str) -> int:
        return self._queues[topic].qsize()
