"""Answers that are sent bit by bit, as one line of JSON for each event."""

import json
from collections.abc import AsyncIterator, Generator

from fastapi.concurrency import iterate_in_threadpool
from fastapi.responses import StreamingResponse

def _respond(lines: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(lines, media_type="application/x-ndjson")


def stream(events: Generator[dict]) -> StreamingResponse:
    async def lines():
        try:
            async for event in iterate_in_threadpool(events):
                yield json.dumps(event) + "\n"
        finally:
            events.close()  # frees the lock right away when the page is closed halfway

    return _respond(lines())


def stream_async(events: AsyncIterator[dict]) -> StreamingResponse:
    async def lines():
        async for event in events:
            yield json.dumps(event) + "\n"

    return _respond(lines())
