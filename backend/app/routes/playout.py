"""Play it out. The logic is in `app/features/playout.py`."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..analysis.judging import board_after
from ..config import current_user_id
from ..db import connect
from ..features import playout
from .inputs import UciMove, check_today

router = APIRouter()


@router.get("/api/playout")
def next_playout(today: date, skip: Annotated[list[int], Query(max_length=500)] = []):
    check_today(today)
    with connect() as conn:
        return playout.next_one(conn, current_user_id(), today, skip)


@router.get("/api/playout/{game_id}")
def one_playout(game_id: int):
    with connect() as conn:
        return playout.load(conn, current_user_id(), game_id)


class Played(BaseModel):
    """Every move from the start of the game, so repetitions count. The user's turn to
    move was at `ply`."""

    ply: int = Field(ge=1)
    moves: list[UciMove] = Field(max_length=1000)
    today: date
    practice: bool = False  # a retry from the middle, which isn't saved


class PlayedMove(Played):
    # After each of the user's moves so far, from their side. Starts with the first position.
    wins: list[Annotated[float, Field(ge=0, le=100)]] = Field(min_length=1, max_length=500)


def save(game_id: int, body: Played, moves: list[str], ended: str) -> dict:
    today = check_today(body.today)
    with connect() as conn:
        return playout.save(
            conn, current_user_id(), game_id, moves, body.ply, ended, today, body.practice
        )


@router.post("/api/playout/{game_id}/move")
async def answer_move(game_id: int, body: PlayedMove):
    """Judges the user's last move and answers it, or says how it ended and saves that."""
    answer = await playout.respond(body.moves, body.ply, body.wins)
    ended, over = answer.pop("ended"), None
    if ended:
        moves = [*body.moves, answer["reply"]] if answer["reply"] else body.moves
        over = await run_in_threadpool(save, game_id, body, moves, ended)
    return {**answer, "over": over}


@router.post("/api/playout/{game_id}/resign")
def resign(game_id: int, body: Played):
    board_after(body.moves)
    return save(game_id, body, body.moves, "resigned")
