"""Serving and answering puzzles. The rules are in `app/features/puzzles.py`."""

from datetime import date

import psycopg
from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..analysis.judging import judge_move
from ..config import current_user_id
from ..db import connect
from ..features import lines, puzzles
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
    # What was played from the puzzle so far, both sides. Empty at the first move.
    line: list[UciMove] = Field([], max_length=2 * (lines.MOVES - 1))


class PuzzleTry(PuzzleReveal):
    move: UciMove
    seconds: float | None = Field(None, ge=0)


async def load_step(puzzle_id: int, line: list[str]) -> tuple[dict, dict]:
    """The puzzle, and the same for the move being asked: later in the line there's
    another position with its own best moves."""
    if len(line) % 2:
        raise HTTPException(422, "It isn't your turn there.")

    def load():
        with connect() as conn:
            found = load_puzzle(conn, puzzle_id)
            return {**found, "moves_before": puzzles.moves_before(conn, found)}

    found = await run_in_threadpool(load)
    if not line:
        return found, found
    moves = found["moves_before"] + line
    tops = await lines.best_two(live, moves)
    return found, {**found, "uci": None, "moves_before": moves, "top_moves": tops}


@router.post("/api/puzzles/{puzzle_id}/try")
async def try_puzzle(puzzle_id: int, body: PuzzleTry):
    """Judges a move and saves the try. The answer is only sent once the puzzle is solved.
    If there's more to find, all it sends is the opponent's reply."""
    today = check_today(body.today)
    found, step = await load_step(puzzle_id, body.line)
    judgement = await judge_move(live, step, body.move)
    correct, replies = judgement["correct"], judgement["reply"]
    win = judgement["win"] if found["color"] == "white" else 100 - judgement["win"]
    goes_on = correct and bool(replies) and await lines.goes_on(
        live, [*step["moves_before"], body.move, replies[0]], len(body.line) // 2 + 1
    )

    def save():
        with connect() as conn:
            next_due = puzzles.save_try(
                conn, current_user_id(), puzzle_id, body.line, body.move, win, correct,
                body.seconds, today, goes_on,
            )
            solved = correct and not goes_on
            return next_due, puzzles.answer(conn, found) if solved else None

    next_due, answer = await run_in_threadpool(save)
    if goes_on:
        return {"reply": replies[0]}
    if not correct:
        judgement["reply"] = replies[:1]  # the best move can turn up later in it
    return {"reply": None, "judgement": judgement, "next_due": next_due, "answer": answer}


def count_as_miss(puzzle_id: int, today: date) -> date:
    with connect() as conn:
        return puzzles.record(conn, current_user_id(), puzzle_id, False, today)


@router.post("/api/puzzles/{puzzle_id}/hint")
async def hint_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Says which piece to move. Counts as a miss, like a wrong move."""
    today = check_today(body.today)
    _, step = await load_step(puzzle_id, body.line)
    next_due = await run_in_threadpool(count_as_miss, puzzle_id, today)
    return {"next_due": next_due, "square": step["top_moves"][0]["move"][:2]}


@router.post("/api/puzzles/{puzzle_id}/reveal")
async def reveal_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Gives the answer. Counts as a miss if the user hadn't answered yet."""
    today = check_today(body.today)
    found, step = await load_step(puzzle_id, body.line)
    next_due = await run_in_threadpool(count_as_miss, puzzle_id, today)

    def load():
        with connect() as conn:
            return puzzles.answer(conn, found)

    return {
        "next_due": next_due,
        "answer": await run_in_threadpool(load),
        "next_move": step["top_moves"][0] if body.line else None,
    }
