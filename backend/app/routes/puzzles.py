"""Serving and answering puzzles. The rules are in `app/puzzles.py`."""

from datetime import date

import psycopg
from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import puzzles
from ..config import current_user_id
from ..db import connect
from ..judging import judge_move
from ..shared import Color, TimeClass, UciMove, check_today, live

router = APIRouter()


def load_puzzle(conn: psycopg.Connection, puzzle_id: int) -> dict:
    puzzle = puzzles.load(conn, current_user_id(), puzzle_id)
    if puzzle is None:
        raise HTTPException(404, "Puzzle not found.")
    return puzzle


@router.get("/api/puzzles/next")
def next_puzzle(
    today: date,
    practice: str | None = None,
    time_class: TimeClass | None = None,
    color: Color | None = None,
    since: date | None = None,
    position: str | None = Query(None, max_length=100),
    max_ply: int | None = Query(None, ge=1),
):
    check_today(today)
    only = puzzles.PuzzleFilter(practice, time_class, color, since, position, max_ply)
    if not only.known():
        raise HTTPException(422, "There's no practice set with that name.")
    with connect() as conn:
        picked = puzzles.pick(conn, current_user_id(), today, only)
        puzzle_id = picked.pop("id")
        puzzle = puzzles.question(load_puzzle(conn, puzzle_id)) if puzzle_id else None
    return {**picked, "puzzle": puzzle}


@router.get("/api/puzzles/{puzzle_id}")
def puzzle(puzzle_id: int):
    with connect() as conn:
        return puzzles.question(load_puzzle(conn, puzzle_id))


class PuzzleReveal(BaseModel):
    today: date


class PuzzleTry(PuzzleReveal):
    move: UciMove
    seconds: float | None = Field(None, ge=0)


@router.post("/api/puzzles/{puzzle_id}/try")
async def try_puzzle(puzzle_id: int, body: PuzzleTry):
    """Judges a move and saves the try. The answer is only sent if the move was right."""
    today = check_today(body.today)

    def load():
        with connect() as conn:
            found = load_puzzle(conn, puzzle_id)
            return {**found, "moves_before": puzzles.moves_before(conn, found)}

    found = await run_in_threadpool(load)
    judgement = await judge_move(live, found, body.move)
    correct = judgement["correct"]
    win = judgement["win"] if found["color"] == "white" else 100 - judgement["win"]

    def save():
        with connect() as conn:
            next_due = puzzles.save_try(
                conn, current_user_id(), puzzle_id, body.move, win, correct, body.seconds, today
            )
            return next_due, puzzles.answer(conn, found) if correct else None

    next_due, answer = await run_in_threadpool(save)
    if not correct:
        judgement["reply"] = judgement["reply"][:1]  # the best move can turn up later in it
    return {
        "judgement": judgement,
        "next_due": next_due,
        "answer": answer,
    }


@router.post("/api/puzzles/{puzzle_id}/hint")
def hint_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Says which piece to move. Counts as a miss, like a wrong move."""
    today = check_today(body.today)
    with connect() as conn:
        found = load_puzzle(conn, puzzle_id)
        next_due = puzzles.record(conn, current_user_id(), puzzle_id, False, today)
    return {"next_due": next_due, "square": found["top_moves"][0]["move"][:2]}


@router.post("/api/puzzles/{puzzle_id}/reveal")
def reveal_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Gives the answer. Counts as a miss if the user hadn't answered yet."""
    today = check_today(body.today)
    with connect() as conn:
        found = load_puzzle(conn, puzzle_id)
        next_due = puzzles.record(conn, current_user_id(), puzzle_id, False, today)
        return {"next_due": next_due, "answer": puzzles.answer(conn, found)}
