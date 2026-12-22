"""A temporary route that shows whether the hosting sends a reply piece by piece."""

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter()


async def five_lines() -> AsyncIterator[str]:
    for number in range(1, 6):
        yield f"data: line {number} of 5\n\n"
        await asyncio.sleep(1)


@router.get("/api/stream-test")
async def stream_test() -> StreamingResponse:
    return StreamingResponse(
        five_lines(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )
