"""The game list, one game's review, and live Stockfish."""

import json
import logging
from collections.abc import AsyncIterator
from typing import Literal

import chess
from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import store
from ..analysis.judging import judge_move
from ..config import ConfigError, current_user_id
from ..db import connect
from ..shared import TimeClass, UciMove, live

log = logging.getLogger("uvicorn.error")
router = APIRouter()


@router.get("/api/games")
def games(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    time_class: TimeClass | None = None,
    result: Literal["won", "lost", "lost-on-time", "draw"] | None = None,
    unreviewed: bool = False,
    search: str = Query("", max_length=100),
):
    on_time = result == "lost-on-time"
    with connect() as conn:
        return store.list_games(
            conn, current_user_id(), limit, offset, time_class,
            "lost" if on_time else result, on_time, unreviewed, search,
        )


@router.get("/api/accounts")
def accounts():
    with connect() as conn:
        return store.list_accounts(conn, current_user_id())


@router.get("/api/analysis")
def analysis():
    with connect() as conn:
        return store.analysis_progress(conn, current_user_id())


@router.get("/api/games/{game_id}")
def game(game_id: int):
    with connect() as conn:
        found = store.get_game(conn, current_user_id(), game_id)
    if found is None:
        raise HTTPException(404, "Game not found.")
    return found


@router.post("/api/games/{game_id}/prioritize", status_code=204)
def prioritize(game_id: int):
    with connect() as conn:
        store.raise_priority(conn, current_user_id(), game_id)


class Reviewed(BaseModel):
    reviewed: bool


@router.post("/api/games/{game_id}/reviewed", status_code=204)
def mark_reviewed(game_id: int, body: Reviewed):
    with connect() as conn:
        if not store.set_reviewed(conn, current_user_id(), game_id, body.reviewed):
            raise HTTPException(404, "Game not found.")


class TriedMove(BaseModel):
    move: UciMove


@router.post("/api/games/{game_id}/mistakes/{ply}/try")
async def try_move(game_id: int, ply: int, body: TriedMove):
    """Judges a move played instead of a mistake. Nothing is saved."""

    def load():
        with connect() as conn:
            return store.get_mistake(conn, current_user_id(), game_id, ply)

    mistake = await run_in_threadpool(load)
    if mistake is None:
        raise HTTPException(404, "There is no checked mistake here.")
    return await judge_move(live, mistake, body.move)


class Position(BaseModel):
    """Every move from the start of the game, so repetitions count."""

    moves: list[UciMove] = Field(max_length=1000)


async def run_live(board: chess.Board) -> AsyncIterator[str]:
    try:
        async for result in live.evaluate(board):
            yield json.dumps(result) + "\n"
    except ConfigError as error:
        yield json.dumps({"error": str(error)}) + "\n"
    except Exception as error:
        log.error("Live analysis failed", exc_info=error)
        yield json.dumps({"error": "Stockfish stopped working. Try again."}) + "\n"


@router.post("/api/evaluate")
async def evaluate_position(body: Position):
    board = chess.Board()
    try:
        for uci in body.moves:
            board.push_uci(uci)
    except ValueError:
        raise HTTPException(422, "That move isn't legal.") from None
    return StreamingResponse(run_live(board), media_type="application/x-ndjson")
