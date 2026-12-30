"""Puzzles. The logic is in `app/features/puzzles/`."""

from datetime import date

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..errors import Invalid
from ..features import puzzles
from ..features.games import moves_before
from ..features.puzzles import lines
from .inputs import Color, TimeClass, UciMove, check_today

router = APIRouter()


def load(puzzle_id: int) -> tuple[dict, list[str]]:
    """The puzzle, and the game up to it."""
    with connect() as conn:
        found = puzzles.load(conn, current_user_id(), puzzle_id)
        return found, moves_before(conn, found["game_id"], found["ply"])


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
        raise Invalid("There's no practice set with that name.")
    with connect() as conn:
        picked = puzzles.pick(conn, current_user_id(), today, only)
        puzzle_id = picked.pop("id")
        found = puzzles.load(conn, current_user_id(), puzzle_id) if puzzle_id else None
    return {**picked, "puzzle": puzzles.question(found) if found else None}


@router.get("/api/puzzles/{puzzle_id}")
def puzzle(puzzle_id: int):
    return puzzles.question(load(puzzle_id)[0])


class PuzzleReveal(BaseModel):
    today: date
    # What was played from the puzzle so far, both sides. Empty at the first move.
    line: list[UciMove] = Field([], max_length=2 * (lines.MOVES - 1))


class PuzzleTry(PuzzleReveal):
    move: UciMove
    seconds: float | None = Field(None, ge=0)


@router.post("/api/puzzles/{puzzle_id}/try")
async def try_puzzle(puzzle_id: int, body: PuzzleTry):
    """Judges a move and saves the try. The answer is only sent once the puzzle is solved.
    If there's more to find, all it sends is the opponent's reply."""
    today = check_today(body.today)
    found, before = await run_in_threadpool(load, puzzle_id)
    position = await puzzles.position_after(found, before, body.line)
    judgement, goes_on = await puzzles.judge_try(position, body.line, body.move)
    correct = judgement["correct"]
    win = judgement["win"] if found["color"] == "white" else 100 - judgement["win"]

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
        return {"reply": judgement["reply"][0]}
    return {"reply": None, "judgement": judgement, "next_due": next_due, "answer": answer}


def count_as_miss(puzzle_id: int, today: date) -> date:
    with connect() as conn:
        return puzzles.record(conn, current_user_id(), puzzle_id, False, today)


@router.post("/api/puzzles/{puzzle_id}/hint")
async def hint_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Says which piece to move. Counts as a miss, like a wrong move."""
    today = check_today(body.today)
    position = await puzzles.position_after(*await run_in_threadpool(load, puzzle_id), body.line)
    next_due = await run_in_threadpool(count_as_miss, puzzle_id, today)
    return {"next_due": next_due, "square": position["top_moves"][0]["move"][:2]}


@router.post("/api/puzzles/{puzzle_id}/reveal")
async def reveal_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Gives the answer. Counts as a miss if the user hadn't answered yet."""
    today = check_today(body.today)
    found, before = await run_in_threadpool(load, puzzle_id)
    position = await puzzles.position_after(found, before, body.line)
    next_due = await run_in_threadpool(count_as_miss, puzzle_id, today)

    def answer():
        with connect() as conn:
            return puzzles.answer(conn, found)

    return {
        "next_due": next_due,
        "answer": await run_in_threadpool(answer),
        "next_move": position["top_moves"][0] if body.line else None,
    }
