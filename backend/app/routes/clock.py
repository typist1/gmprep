"""Decide now. The logic is in `app/features/clock.py`."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..features import clock
from ..shared import Day, UciMove, user_day

router = APIRouter()


@router.get("/api/clock")
def next_round(day: Annotated[Day, Depends(user_day)]):
    """The positions of a new round, without anything about how they went."""
    user_id = current_user_id()
    with connect() as conn:
        left = clock.positions_left(conn, user_id)
        values = {"user_id": user_id, "time_class": left["time_class"]}
        positions = conn.execute(clock.ROUND, values).fetchall()
        done = conn.execute(
            clock.ROUND_DAYS, {"user_id": user_id, "today": day.today, "zone": day.zone}
        ).fetchone()["today"]
    return {
        "positions": [{name: found[name] for name in clock.QUESTION} for found in positions],
        "size": clock.SIZE,
        "done_today": done,
        "left": left["count"],
    }


@router.get("/api/clock/so-far/{time_class}")
def so_far(time_class: str):
    """Every try in this kind of game, next to what the user played in those games."""
    with connect() as conn:
        values = {"user_id": current_user_id(), "time_class": time_class}
        return conn.execute(clock.SO_FAR, values).fetchone()


class Choice(BaseModel):
    move: UciMove | None  # None = the time ran out
    seconds: float = Field(ge=0)


@router.post("/api/clock/{move_id}")
async def choose(move_id: int, body: Choice):
    """Judges the choice, saves it and gives the answer."""
    user_id = current_user_id()

    def find():
        with connect() as conn:
            return clock.load(conn, user_id, move_id)

    found = await run_in_threadpool(find)
    judgement = await clock.judge(found, body.move) if body.move else None

    def keep():
        with connect() as conn:
            good = bool(judgement and judgement["correct"])
            clock.save(conn, user_id, move_id, body.move, good, body.seconds)

    await run_in_threadpool(keep)
    return {
        "judgement": judgement,
        "answer": {
            **{name: found[name] for name in clock.ANSWER}, "best": clock.best_lines(found)[0]
        },
    }
