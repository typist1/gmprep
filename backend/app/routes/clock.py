"""Decide now. The logic is in `app/features/clock.py`."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..features import clock
from .inputs import UciMove, UserDay

router = APIRouter()


@router.get("/api/clock")
def next_round(day: UserDay):
    with connect() as conn:
        return clock.next_round(conn, current_user_id(), day)


@router.get("/api/clock/so-far/{time_class}")
def so_far(time_class: str):
    with connect() as conn:
        return clock.so_far(conn, current_user_id(), time_class)


class Choice(BaseModel):
    move: UciMove | None  # None = the time ran out
    seconds: float = Field(ge=0)


@router.post("/api/clock/{move_id}")
async def choose(move_id: int, body: Choice):
    """Judges the choice, saves it and gives the answer."""
    user_id = current_user_id()

    def load():
        with connect() as conn:
            return clock.load(conn, user_id, move_id)

    found = await run_in_threadpool(load)
    judgement = await clock.judge(found, body.move) if body.move else None

    def save():
        with connect() as conn:
            good = bool(judgement and judgement["correct"])
            clock.save(conn, user_id, move_id, body.move, good, body.seconds)

    await run_in_threadpool(save)
    return {"judgement": judgement, "answer": clock.answer(found)}
