"""One puzzle: what may be shown when, judging the tries, and when it comes back."""

from datetime import date, timedelta
from uuid import UUID

from psycopg import Connection

from ...analysis import clarity, motifs
from ...analysis.judging import judge_move
from ...errors import Invalid, NotFound
from ...shared import live
from ..games import moves_before
from . import lines
from .picking import MINE, TIME_LEFT

PUZZLE = f"""
select mi.id, g.id as game_id, g.white, g.black, g.white_rating, g.black_rating, g.time_class,
  g.date_played, m.ply, m.color, m.san, m.uci, m.fen_before, m.time_spent, m.cp_before,
  m.mate_before, m.cp_after, m.mate_after, m.best_move, m.win_before, m.win_after, m.win_lost,
  m.label, m.phase, m.clock_seconds, mi.top_moves, mi.punishing_line, mi.eval_by_depth,
  (select uci from public.moves p where p.game_id = g.id and p.ply = m.ply - 1) as last_move,
  (select fen_before from public.moves p where p.game_id = g.id and p.ply = m.ply - 1)
    as fen_earlier,
  {TIME_LEFT} as time_left
{MINE} and mi.id = %(id)s
"""

# Safe to send before the user answers. Anything else could give the answer away.
QUESTION = (
    "id white black white_rating black_rating time_class date_played color fen_before"
    " last_move time_left time_spent"
).split()

ANSWER = (
    "ply color san uci clock_seconds time_spent cp_before mate_before cp_after mate_after"
    " best_move win_before win_after win_lost label phase top_moves punishing_line"
).split()


def days_until_next(streak: int) -> int:
    """How long a puzzle rests after this many right answers in a row."""
    return {0: 1, 1: 3, 2: 7}.get(streak, 21)


def load(conn: Connection, user_id: UUID, puzzle_id: int) -> dict:
    """Everything about a puzzle, answer included. Send only question() or answer()."""
    found = conn.execute(PUZZLE, {"user_id": user_id, "id": puzzle_id}).fetchone()
    if found is None:
        raise NotFound("Puzzle not found.")
    return found


def question(puzzle: dict) -> dict:
    return {name: puzzle[name] for name in QUESTION}


def answer(conn: Connection, puzzle: dict) -> dict:
    return {
        "game_id": puzzle["game_id"],
        "moves_before": moves_before(conn, puzzle["game_id"], puzzle["ply"]),
        "move": {name: puzzle[name] for name in ANSWER}
        | {
            "clarity": clarity.classify(*(puzzle[name] for name in clarity.INPUTS)),
            "tactics": motifs.tactics(*(puzzle[name] for name in motifs.INPUTS)),
        },
    }


def record(
    conn: Connection, user_id: UUID, puzzle_id: int, correct: bool, today: date
) -> date:
    """Updates the schedule if the puzzle is new or due, which makes only the first
    try count. Returns the day it comes back."""
    with conn.transaction():
        streak = 1 if correct else 0
        days = days_until_next(streak)
        created = conn.execute(
            "insert into public.puzzle_progress"
            " (user_id, mistake_id, next_due, interval_days, streak)"
            " values (%s, %s, %s, %s, %s) on conflict do nothing returning next_due",
            (user_id, puzzle_id, today + timedelta(days), days, streak),
        ).fetchone()
        if created:
            return created["next_due"]
        progress = conn.execute(
            "select next_due, streak from public.puzzle_progress"
            " where user_id = %s and mistake_id = %s for update",
            (user_id, puzzle_id),
        ).fetchone()
        if progress["next_due"] > today:
            return progress["next_due"]
        streak = progress["streak"] + 1 if correct else 0
        days = days_until_next(streak)
        return conn.execute(
            "update public.puzzle_progress set next_due = %s, interval_days = %s, streak = %s"
            " where user_id = %s and mistake_id = %s returning next_due",
            (today + timedelta(days), days, streak, user_id, puzzle_id),
        ).fetchone()["next_due"]


def save_try(
    conn: Connection,
    user_id: UUID,
    puzzle_id: int,
    line: list[str],
    move: str,
    win: float,
    correct: bool,
    seconds: float | None,
    today: date,
    goes_on: bool,
) -> date | None:
    """Keeps the try and updates the schedule together. `win` is from the user's side and
    `line` is what was played from the puzzle before this move.

    A right move that isn't the last one leaves the schedule alone and returns None. The
    puzzle is only solved once the whole line is found.
    """
    with conn.transaction():
        conn.execute(
            "insert into public.attempts"
            " (user_id, mistake_id, line, move_tried, win_percent, correct, seconds_taken)"
            " values (%s, %s, %s, %s, %s, %s, %s)",
            (user_id, puzzle_id, line, move, win, correct, seconds),
        )
        return None if goes_on else record(conn, user_id, puzzle_id, correct, today)


async def position_after(puzzle: dict, before: list[str], line: list[str]) -> dict:
    """The puzzle at the move being asked: later in the line there's another position with
    its own best moves. `before` is the game up to the puzzle."""
    if len(line) % 2:
        raise Invalid("It isn't your turn there.")
    if not line:
        return {**puzzle, "moves_before": before}
    moves = before + line
    return {**puzzle, "uci": None, "moves_before": moves, "top_moves": await lines.best_two(moves)}


async def judge_try(position: dict, line: list[str], move: str) -> tuple[dict, bool]:
    """Judges a move from position_after(), and says whether there's more to find after it."""
    judgement = await judge_move(live, position, move)
    correct, replies = judgement["correct"], judgement["reply"]
    goes_on = correct and bool(replies) and await lines.goes_on(
        [*position["moves_before"], move, replies[0]], len(line) // 2 + 1
    )
    if not correct:
        judgement["reply"] = replies[:1]  # the best move can turn up later in it
    return judgement, goes_on
