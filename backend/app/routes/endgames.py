"""Endgames. The logic is in `app/features/endgames/`."""

from datetime import date

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..features.endgames import exercises, playing
from ..shared import Day
from .inputs import UciMove, UserDay

router = APIRouter()


@router.get("/api/endgames")
def endgames(day: UserDay):
    with connect() as conn:
        return exercises.page(conn, current_user_id(), day)


@router.post("/api/endgames/check")
def check_one():
    """Looks up one more position from the user's games. The page asks until none are left."""
    return {"to_check": exercises.check_one(current_user_id())}


class Played(BaseModel):
    """Every move from where the endgame starts, both sides."""

    key: str = Field(max_length=40)
    moves: list[UciMove] = Field(max_length=2 * max(playing.ENOUGH.values()))


def load(key: str) -> exercises.Exercise:
    with connect() as conn:
        return exercises.load(conn, current_user_id(), key)


def save(exercise: exercises.Exercise, day: Day, kept: bool, moves: list[str]) -> date:
    with connect() as conn:
        return exercises.save(
            conn, current_user_id(), exercise.position, day.today, kept, moves
        )


@router.post("/api/endgames/move")
async def answer_move(body: Played, day: UserDay):
    """Judges the user's last move. A right one gets a reply, until it's over."""
    exercise = await run_in_threadpool(load, body.key)
    answer = await playing.judge(exercise, body.moves)
    ended, kept = answer["ended"], answer["kept"]
    next_due = None
    if ended:
        next_due = await run_in_threadpool(save, exercise, day, kept, body.moves)
    return {**answer, "next_due": next_due, "idea": exercise.idea if ended and kept else None}


@router.post("/api/endgames/show")
def show_moves(body: Played, day: UserDay):
    """The moves that keep the result, best first. Asking counts as giving it away."""
    exercise = load(body.key)
    moves = playing.right_moves(exercise, body.moves)
    next_due = save(exercise, day, False, body.moves)
    return {"moves": moves, "next_due": next_due, "idea": exercise.idea}
