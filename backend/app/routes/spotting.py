"""Is it safe? The logic is in `app/features/spotting.py`."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..config import current_user_id
from ..db import connect
from ..features import spotting
from .inputs import UciMove

router = APIRouter()


@router.get("/api/spot")
def next_round():
    with connect() as conn:
        return {"positions": spotting.next_round(conn, current_user_id())}


@router.get("/api/spot/so-far")
def so_far():
    with connect() as conn:
        return spotting.so_far(conn, current_user_id())


class Answer(BaseModel):
    reply: UciMove | None  # how the opponent punishes it, None = it's safe


@router.post("/api/spot/{move_id}")
async def answer(move_id: int, body: Answer):
    """Judges the answer, saves the first one and explains it."""
    user_id = current_user_id()

    def load():
        with connect() as conn:
            return spotting.load(conn, user_id, move_id)

    result = await spotting.answer(await run_in_threadpool(load), body.reply)

    def save():
        with connect() as conn:
            spotting.save(conn, user_id, move_id, result["unsafe"], body.reply, result["found"])

    await run_in_threadpool(save)
    return result
