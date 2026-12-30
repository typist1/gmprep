"""Live Stockfish for the board on any page. The engine is in `app/analysis/live.py`."""

import logging
from collections.abc import AsyncIterator

import chess
from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..analysis.judging import board_after
from ..config import ConfigError
from ..shared import live
from .inputs import UciMove
from .streaming import stream_async

log = logging.getLogger("uvicorn.error")
router = APIRouter()


class Position(BaseModel):
    """Every move from the start of the game, so repetitions count."""

    moves: list[UciMove] = Field(max_length=1000)


async def results(board: chess.Board) -> AsyncIterator[dict]:
    try:
        async for result in live.evaluate(board):
            yield result
    except ConfigError as error:
        yield {"error": str(error)}
    except Exception as error:
        log.error("Live analysis failed", exc_info=error)
        yield {"error": "Stockfish stopped working. Try again."}


@router.post("/api/evaluate")
async def evaluate_position(body: Position):
    return stream_async(results(board_after(body.moves)))
