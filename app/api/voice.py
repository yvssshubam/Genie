"""The voice, in and out. Nothing is saved or ordered here.

In: the page sends the sound of a message, and gets the words. Out: it names Genie's newest answer,
and gets the sound."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict

from app.api.visitor import CurrentUserId, check_origin
from app.db.session import transaction
from app.services import aloud, listening, speaking

router = APIRouter(prefix="/api/voice", dependencies=[Depends(check_origin)])


class Words(BaseModel):
    text: str
    is_cut: bool


async def read_clip(request: Request, user_id: CurrentUserId) -> bytes:
    """The body is the sound itself. It is read only for somebody who is logged in (`user_id`), and
    only up to our limit."""
    clip = bytearray()
    async for part in request.stream():
        clip += part
        if len(clip) > listening.LARGEST_CLIP:
            raise listening.too_long()
    return bytes(clip)


@router.post("/words")
def write_down(user_id: CurrentUserId, clip: Annotated[bytes, Depends(read_clip)]) -> Words:
    heard = listening.write_down(user_id, clip)
    return Words(text=heard.text, is_cut=heard.is_cut)


class AnswerOnThePage(BaseModel):
    """Which answer to read. Its words are never sent: our server makes them itself."""

    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    message_id: int
    preview_id: UUID | None = None  # the order on the checkout page


@router.post("/answer")
def read_aloud(body: AnswerOnThePage, user_id: CurrentUserId) -> Response:
    with transaction() as db:
        answer = aloud.newest_answer(db, user_id, **body.model_dump())
    sound = speaking.say(user_id, answer)  # after the transaction: it can take seconds
    return Response(sound, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
