"""In-process real-time pub/sub for staff inbox SSE notifications."""

import asyncio
import json
import threading
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from uuid import UUID


class ConversationEventBroker:
    """Thread-safe broker bridging sync channel handlers and async SSE streams."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[
            UUID, set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]]
        ] = defaultdict(set)

    def publish(self, business_id: UUID, conversation_id: UUID | None, kind: str) -> None:
        payload = json.dumps(
            {
                "conversation_id": str(conversation_id) if conversation_id else None,
                "kind": kind,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        with self._lock:
            targets = list(self._subscribers.get(business_id, ()))
        for loop, queue in targets:
            if loop.is_closed():
                continue
            loop.call_soon_threadsafe(self._enqueue, queue, payload)

    @staticmethod
    def _enqueue(queue: asyncio.Queue[str], payload: str) -> None:
        if queue.full():
            with suppress(asyncio.QueueEmpty):
                queue.get_nowait()
        with suppress(asyncio.QueueFull):
            queue.put_nowait(payload)

    @asynccontextmanager
    async def subscribe(self, business_id: UUID) -> AsyncIterator[asyncio.Queue[str]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
        entry = (loop, queue)
        with self._lock:
            self._subscribers[business_id].add(entry)
        try:
            yield queue
        finally:
            with self._lock:
                bucket = self._subscribers.get(business_id)
                if bucket is not None:
                    bucket.discard(entry)
                    if not bucket:
                        self._subscribers.pop(business_id, None)


conversation_events = ConversationEventBroker()
