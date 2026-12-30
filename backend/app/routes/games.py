"""The game list and one game's review. The logic is in `app/features/games.py`."""

from typing import Literal

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..analysis.judging import judge_move
from ..config import current_user_id
from ..db import connect
from ..features import games
from ..shared import live
from .inputs import TimeClass, UciMove

router = APIRouter()


@router.get("/api/games")
def list_games(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    time_class: TimeClass | None = None,
    result: Literal["won", "lost", "lost-on-time", "draw"] | None = None,
    unreviewed: bool = False,
    search: str = Query("", max_length=100),
):
    on_time = result == "lost-on-time"
    with connect() as conn:
        return games.list_games(
            conn, current_user_id(), limit, offset, time_class,
            "lost" if on_time else result, on_time, unreviewed, search,
        )


@router.get("/api/analysis")
def analysis_progress():
    with connect() as conn:
        return games.analysis_progress(conn, current_user_id())


@router.get("/api/games/{game_id}")
def one_game(game_id: int):
    with connect() as conn:
        return games.get_game(conn, current_user_id(), game_id)


@router.post("/api/games/{game_id}/prioritize", status_code=204)
def prioritize(game_id: int):
    with connect() as conn:
        games.raise_priority(conn, current_user_id(), game_id)


class Reviewed(BaseModel):
    reviewed: bool


@router.post("/api/games/{game_id}/reviewed", status_code=204)
def mark_reviewed(game_id: int, body: Reviewed):
    with connect() as conn:
        games.set_reviewed(conn, current_user_id(), game_id, body.reviewed)


class TriedMove(BaseModel):
    move: UciMove


@router.post("/api/games/{game_id}/mistakes/{ply}/try")
async def try_move(game_id: int, ply: int, body: TriedMove):
    """Judges a move played instead of a mistake. Nothing is saved."""

    def load():
        with connect() as conn:
            return games.get_mistake(conn, current_user_id(), game_id, ply)

    mistake = await run_in_threadpool(load)
    return await judge_move(live, mistake, body.move)
