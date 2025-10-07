from datetime import datetime
from sse_starlette.sse import EventSourceResponse
import asyncio
from typing import AsyncGenerator

# Simple in-memory broadcaster (demo). Replace with Redis pubsub if needed.
subscribers = set()

async def event_generator() -> AsyncGenerator[dict, None]:
    queue = asyncio.Queue()
    subscribers.add(queue)
    try:
        while True:
            data = await queue.get()
            yield {
                "event": "alert",
                "id": str(datetime.utcnow().timestamp()),
                "data": data,
            }
    finally:
        subscribers.remove(queue)

async def broadcast(data: str):
    for q in list(subscribers):
        await q.put(data)