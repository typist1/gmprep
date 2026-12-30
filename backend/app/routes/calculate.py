"""Calculate. The logic is in `app/features/calculate/`."""

from typing import Literal

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..errors import Invalid
from ..features.calculate import grading, positions
from .inputs import UciMove

router = APIRouter()
MOST_CANDIDATES = 8
MOST_PLIES = 12


@router.get("/api/calculate")
def next_position():
    with connect() as conn:
        return positions.next_one(conn, current_user_id())


@router.get("/api/calculate/{move_id}")
def one_position(move_id: int):
    with connect() as conn:
        return positions.question(positions.load(conn, current_user_id(), move_id))


class Written(BaseModel):
    """What the user worked out. Without a line they only want the answer."""

    candidates: list[UciMove] = Field([], max_length=MOST_CANDIDATES)
    line: list[UciMove] = Field([], max_length=MOST_PLIES)
    verdict: Literal["winning", "better", "even", "worse", "losing"] | None = None
    seconds: float = Field(ge=0)


@router.post("/api/calculate/{move_id}")
async def check_line(move_id: int, body: Written):
    """Grades the line, saves the first try and gives the answer."""
    if bool(body.line) != bool(body.verdict):
        raise Invalid("Write down a line and who is better at the end of it.")
    user_id = current_user_id()

    def load():
        with connect() as conn:
            return positions.load(conn, user_id, move_id)

    found = await run_in_threadpool(load)
    result = None
    if body.line:
        result = await grading.mark(found, body.candidates, body.line, body.verdict)

    def save():
        with connect() as conn:
            positions.save(
                conn, user_id, move_id, body.candidates, body.line, body.verdict,
                body.seconds, result,
            )

    await run_in_threadpool(save)
    return {"result": result, "answer": positions.answer(found)}
