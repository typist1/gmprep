"""Endgames. The logic is in `app/features/endgames/`.

The server judges every move and saves how it went. The page sends every move each time,
and nothing is kept between moves.
"""

import logging
from datetime import date
from typing import Annotated
from uuid import UUID

import chess
import chess.engine
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from psycopg import Connection
from pydantic import BaseModel, Field

from ..config import ConfigError, current_user_id
from ..db import connect
from ..features.endgames.exercises import (
    Exercise, known_ones, memories, own_ones, progress, save, waiting,
)
from ..features.endgames.tablebase import OTHER_SIDE, WORTH, Unavailable, keeping, look_up
from ..features.endgames.theory import BY_KEY
from ..features.playout import ended_by_rule
from ..shared import Day, UciMove, live, user_day

log = logging.getLogger("uvicorn.error")
router = APIRouter()

MOVE_SECONDS = 0.5
CHOICES = 4  # of Stockfish's favorite moves

# After this many of the user's moves it's enough. A win takes longer to finish.
ENOUGH = {"win": 40, "draw": 15}


def exercise_for(conn: Connection, user_id: UUID, key: str) -> Exercise:
    exercises = known_ones() if key in BY_KEY else own_ones(conn, user_id)[0]
    for exercise in exercises:
        if exercise.key == key:
            return exercise
    raise HTTPException(404, "That endgame isn't there anymore.")


def for_page(exercise: Exercise) -> dict:
    """Nothing that gives the answer away."""
    return {
        "key": exercise.key, "goal": exercise.goal, "ply": exercise.ply,
        "color": "white" if exercise.ply % 2 else "black",
        "fen": f"{exercise.position} 0 {(exercise.ply + 1) // 2}",
        **exercise.about,
    }


@router.get("/api/endgames")
def endgames(day: Annotated[Day, Depends(user_day)]):
    """All of them with how they went, the one to play next, and how many positions from the
    user's games still have to be looked up."""
    user_id = current_user_id()
    with connect() as conn:
        mine, unsure = own_ones(conn, user_id)
        known = memories(conn, user_id)
    exercises = mine + known_ones()
    left = waiting(exercises, known, day.today)
    rows = []
    for exercise in exercises:
        memory = known[exercise.position]
        rows.append({**for_page(exercise), "next_due": memory.due, "kept": memory.kept})
    return {
        "endgames": rows,
        "next": left[0].key if left else None,
        "to_check": len(unsure),
        "session": progress(known, len(left), day.today),
    }


@router.post("/api/endgames/check")
def check_one():
    """Looks up one more position from the user's games. The page asks until none are left."""
    def unsure() -> list[str]:
        with connect() as conn:
            return own_ones(conn, current_user_id())[1]

    if left := unsure():
        look(left[0])
        left = unsure()  # the same game can have another one
    return {"to_check": len(left)}


def look(position: str) -> dict:
    try:
        return look_up(position)
    except Unavailable as problem:
        raise HTTPException(503, str(problem)) from None


def ask(position: str) -> dict:
    answer = look(position)
    if answer["result"] is None:
        raise HTTPException(503, "Lichess's tablebase doesn't know this position.")
    return answer


class Played(BaseModel):
    """Every move from where the endgame starts, both sides."""

    key: str = Field(max_length=40)
    moves: list[UciMove] = Field(max_length=2 * max(ENOUGH.values()))


def board_after(position: str, moves: list[str]) -> chess.Board:
    board = chess.Board(f"{position} 0 1")
    try:
        for uci in moves:
            board.push_uci(uci)
    except ValueError:
        raise HTTPException(422, "That move isn't legal.") from None
    return board


def is_finished(board: chess.Board, winner: chess.Color) -> bool:
    """Only the king is left against a queen or rook, and every player knows how to win that."""
    heavy = board.pieces(chess.QUEEN, winner) | board.pieces(chess.ROOK, winner)
    return bool(heavy) and board.occupied_co[not winner].bit_count() == 1


async def choose_reply(board: chess.Board, answer: dict) -> str:
    """The move that makes it hardest: the longest way to mate when it's lost, and otherwise
    what Stockfish likes best among the moves that don't lose."""
    moves = keeping(answer)
    if answer["result"] == "loss":
        if all(move["mate"] is not None for move in moves):
            return max(moves, key=lambda move: move["mate"])["uci"]
        return moves[0]["uci"]
    allowed = [move["uci"] for move in moves]
    try:
        found = await live.check(board, depth=30, seconds=MOVE_SECONDS, count=CHOICES)
    except (chess.engine.EngineError, OSError, ConfigError) as error:
        log.warning("Stockfish couldn't choose a move", exc_info=error)
        found = None
    liked = [line["move"] for line in found["lines"]] if found else []
    choices = [uci for uci in liked if uci in allowed] or allowed
    return next((uci for uci in choices if not came_up(board, uci)), choices[0])


def came_up(board: chess.Board, uci: str) -> bool:
    """Whether this move repeats a position, which tries nothing new."""
    board.push_uci(uci)
    repeated = board.is_repetition(2)
    board.pop()
    return repeated


def keep_try(exercise: Exercise, day: Day, kept: bool, moves: list[str]) -> date:
    with connect() as conn:
        return save(conn, current_user_id(), exercise.position, day.today, kept, moves)


def load(key: str) -> Exercise:
    with connect() as conn:
        return exercise_for(conn, current_user_id(), key)


@router.post("/api/endgames/move")
async def answer_move(body: Played, day: Annotated[Day, Depends(user_day)]):
    """Judges the user's last move. A right one gets a reply, until it's over."""
    exercise = await run_in_threadpool(load, body.key)
    if len(body.moves) % 2 == 0:
        raise HTTPException(422, "It isn't the other side's turn.")
    board = board_after(exercise.position, body.moves)
    mine, wins = not board.turn, exercise.goal == "win"

    reply, answer = None, None
    ended = ended_by_rule(board)
    if ended:
        result = "win" if ended == "checkmate" else "draw"
    else:
        answer = await run_in_threadpool(ask, board.epd())
        result = OTHER_SIDE[answer["result"]]
    if WORTH[result] >= WORTH[exercise.goal] and not ended:
        if wins and is_finished(board, mine):
            ended = "finished"
        elif len(body.moves) // 2 + 1 >= ENOUGH[exercise.goal]:
            ended = "held"
        else:
            reply = await choose_reply(board, answer)
            board.push_uci(reply)
            ended = ended_by_rule(board)
            if ended:  # the other side can only get a draw this way
                result = "draw"
            elif wins and is_finished(board, mine):
                ended = "finished"
    elif not ended:
        ended = "slipped"
        reply = answer["moves"][0]["uci"]

    kept = WORTH[result] >= WORTH[exercise.goal]
    next_due = None
    if ended:
        next_due = await run_in_threadpool(keep_try, exercise, day, kept, body.moves)
    return {
        "result": result,  # for the user, after their move
        "kept": kept,
        "reply": reply,  # what punishes a move that gave the result away
        "ended": ended,
        "original": body.moves == [exercise.played],
        "next_due": next_due,
        "idea": exercise.idea if ended and kept else None,
    }


@router.post("/api/endgames/show")
def show_moves(body: Played, day: Annotated[Day, Depends(user_day)]):
    """The moves that keep the result, best first. Asking counts as giving it away."""
    exercise = load(body.key)
    if len(body.moves) % 2:
        raise HTTPException(422, "It isn't your turn.")
    board = board_after(exercise.position, body.moves)
    answer = ask(board.epd())
    if WORTH[answer["result"]] < WORTH[exercise.goal]:
        raise HTTPException(422, "The result is already gone here.")
    next_due = keep_try(exercise, day, False, body.moves)
    moves = [move["uci"] for move in keeping(answer)]
    return {"moves": moves, "next_due": next_due, "idea": exercise.idea}
