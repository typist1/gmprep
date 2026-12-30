"""Winning positions from games the user didn't win, to play out against Stockfish.

The page sends every move each time and nothing is kept between moves. The server decides
when it's over and saves it then. The reasons are in docs/features/playout.md.
"""

import asyncio
import logging
from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

import chess
import chess.engine
from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from psycopg import Connection
from pydantic import BaseModel, Field

from ..analysis.engine import score_values
from ..analysis.evaluation import label_for
from ..config import current_user_id
from ..db import connect
from ..shared import Day, Step, UciMove, check_today, live
from ..store import OUTCOME
from .puzzles import TIME_LEFT

log = logging.getLogger("uvicorn.error")
router = APIRouter()

MOVE_SECONDS = 0.5
TRIES = 3  # when another tab takes Stockfish

# All of these are win %, from the user's side.
WINNING = 85
AS_GOOD_AS_WON = 97.5  # about 10 pawns
EVEN = 50

RESIGN_AFTER = 3  # moves in a row that are as good as won
STOP_AFTER = 2  # moves in a row with the win gone
HELD_MOVES = 40

# The names in playouts.ended that count as winning it. The others are 'checkmated',
# 'stalemate', 'repetition', 'fifty moves', 'material', 'slipped' and 'resigned'.
CONVERTED = {"checkmate", "stockfish resigned", "held"}

SESSION_EVERY = 3  # days

# One per game: the last calm turn that was winning, where the user's own move kept it.
# So the win lasted, and it isn't about finding a single move. Once tried, it stays the same.
FOUND = f"""
select distinct on (g.id) g.id as game_id, g.white, g.black, g.white_rating, g.black_rating,
  g.time_class, g.date_played, g.ended, {OUTCOME} as outcome, ug.color,
  m.ply, m.fen_before, m.cp_before, m.mate_before, m.win_before, m.best_move,
  before.uci as last_move, {TIME_LEFT} as time_left,
  (select l.win_after >= 75 from public.moves l where l.game_id = g.id and l.color = ug.color
   order by l.ply desc limit 1) as still_winning,
  pp.next_due, pp.interval_days
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
join public.moves before on before.game_id = g.id and before.ply = m.ply - 1
left join public.playout_progress pp on pp.game_id = g.id and pp.user_id = ug.user_id
where ug.user_id = %(user_id)s and g.result <> ug.color and g.status in ('first', 'second')
  and case when pp.ply is not null then m.ply = pp.ply else
    m.win_before between {WINNING} and 97 and m.mate_before is null and m.win_after >= {WINNING}
    and before.san not like '%%x%%' and before.san not like '%%+%%' end
order by g.id, m.ply desc
"""

# Due ones first, missed before won, then the newest games.
PICK = f"""
with found as ({FOUND})
select count(*)::int as total,
  count(*) filter (where next_due <= %(today)s)::int as due,
  count(*) filter (where next_due is null)::int as fresh,
  min(next_due) filter (where next_due > %(today)s) as next_due,
  (select game_id from found
   where (next_due is null or next_due <= %(today)s) and game_id <> all(%(skip)s)
   order by next_due is null, interval_days, next_due, date_played desc nulls last, game_id desc
   limit 1) as game_id
from found
"""


def pick(conn: Connection, user_id: UUID, today: date, skip: list[int] | None = None) -> dict:
    """What is waiting, and the game to play next, or None."""
    values = {"user_id": user_id, "today": today, "skip": skip or []}
    return conn.execute(PICK, values).fetchone()


def moves_until(conn: Connection, game_id: int, ply: int) -> list[str]:
    rows = conn.execute(
        "select uci from public.moves where game_id = %s and ply < %s order by ply",
        (game_id, ply),
    )
    return [row["uci"] for row in rows]


def load(conn: Connection, user_id: UUID, game_id: int) -> dict | None:
    values = {"user_id": user_id, "game_id": game_id}
    found = conn.execute(
        f"select * from ({FOUND}) as found where game_id = %(game_id)s", values
    ).fetchone()
    if found is None:
        return None
    win = found.pop("win_before")
    start = {
        "cp": found.pop("cp_before"),
        "mate": found.pop("mate_before"),
        "win": win if found["color"] == "white" else 100 - win,  # White's side
    }
    return {**found, "start": start, "moves_before": moves_until(conn, game_id, found["ply"])}


def days_until_next(streak: int) -> int:
    return {0: 1, 1: 7}.get(streak, 30)


def record(
    conn: Connection, user_id: UUID, game_id: int, ply: int, converted: bool, today: date
) -> date:
    """Like puzzles.record: only the first try while it's new or due changes the schedule.
    Returns the day it comes back."""
    with conn.transaction():
        progress = conn.execute(
            "select next_due, streak from public.playout_progress"
            " where user_id = %s and game_id = %s for update",
            (user_id, game_id),
        ).fetchone()
        if progress and progress["next_due"] > today:
            return progress["next_due"]
        streak = (progress["streak"] if progress else 0) + 1 if converted else 0
        days = days_until_next(streak)
        return conn.execute(
            "insert into public.playout_progress"
            " (user_id, game_id, ply, next_due, interval_days, streak)"
            " values (%s, %s, %s, %s, %s, %s) on conflict (user_id, game_id) do update"
            " set next_due = excluded.next_due, interval_days = excluded.interval_days,"
            " streak = excluded.streak returning next_due",
            (user_id, game_id, ply, today + timedelta(days), days, streak),
        ).fetchone()["next_due"]


def step(conn: Connection, user_id: UUID, day: Day) -> Step:
    """One every few days. `training.fit` makes room for it."""
    last = conn.execute(
        "select max((played_at at time zone %s)::date) as day from public.playouts"
        " where user_id = %s", (day.zone, user_id),
    ).fetchone()["day"]
    if last == day.today:
        return Step("playout", 1, 1)
    if last and day.today - last < timedelta(SESSION_EVERY):
        return Step("playout", 0, 0)
    waiting = pick(conn, user_id, day.today)["game_id"] is not None
    return Step("playout", 0, int(waiting))


def ended_by_rule(board: chess.Board) -> str | None:
    """Whether the game is over on the board. Draws need no claim, like on Chess.com."""
    if board.is_checkmate():
        return "checkmate"
    if board.is_stalemate():
        return "stalemate"
    if board.is_insufficient_material():
        return "material"
    if board.is_repetition(3):
        return "repetition"
    return "fifty moves" if board.is_fifty_moves() else None


def ended_by_eval(wins: list[float]) -> str | None:
    """Whether there's no point in going on. `wins` starts with the starting position and
    has one more after every move of the user, from their side."""
    after = wins[1:]
    if len(after) >= RESIGN_AFTER and min(after[-RESIGN_AFTER:]) >= AS_GOOD_AS_WON:
        return "stockfish resigned"
    if len(after) >= STOP_AFTER and max(after[-STOP_AFTER:]) <= EVEN:
        return "slipped"
    if len(after) >= HELD_MOVES and after[-1] >= WINNING:
        return "held"
    return None


_searching = asyncio.Lock()  # two playouts would keep stopping each other


async def search(board: chess.Board) -> dict:
    """Stockfish's answer to a position. Tries again when another tab takes the engine."""
    try:
        async with _searching:
            for _ in range(TRIES):
                result = await live.check(board, depth=30, seconds=MOVE_SECONDS)
                if result:
                    return result
    except chess.engine.EngineError as error:
        log.error("Could not answer a move", exc_info=error)
        raise HTTPException(503, "Stockfish stopped working. Your move is still here.") from None
    raise HTTPException(409, "Stockfish is busy in another tab. Your move is still here.")


class Played(BaseModel):
    """Every move from the start of the game, so repetitions count. The user's turn to
    move was at `ply`."""

    ply: int = Field(ge=1)
    moves: list[UciMove] = Field(max_length=1000)
    today: date
    practice: bool = False  # a retry from the middle, which isn't saved

    def board(self) -> chess.Board:
        board = chess.Board()
        try:
            for uci in self.moves:
                board.push_uci(uci)
        except ValueError:
            raise HTTPException(422, "That move isn't legal.") from None
        return board


class PlayedMove(Played):
    # After each of the user's moves so far, from their side. Starts with the first position.
    wins: list[Annotated[float, Field(ge=0, le=100)]] = Field(min_length=1, max_length=500)


def save(game_id: int, body: Played, ended: str, converted: bool) -> date | None:
    """Keeps a finished one. Returns the day it comes back."""
    check_today(body.today)
    user_id = current_user_id()
    with connect() as conn, conn.transaction():
        if load(conn, user_id, game_id) is None:
            raise HTTPException(404, "That position isn't there anymore.")
        # The page can be older than a new analysis, so it says where it started.
        started = body.moves[: body.ply - 1]
        if len(started) < body.ply - 1 or started != moves_until(conn, game_id, body.ply):
            raise HTTPException(422, "These moves don't start from your game.")
        if body.practice:
            return None
        conn.execute(
            "insert into public.playouts (user_id, game_id, ply, moves, ended, converted)"
            " values (%s, %s, %s, %s, %s, %s)",
            (user_id, game_id, body.ply, body.moves[body.ply - 1 :], ended, converted),
        )
        return record(conn, user_id, game_id, body.ply, converted, body.today)


@router.get("/api/playout")
def next_playout(today: date, skip: Annotated[list[int], Query(max_length=500)] = []):
    """The position to play next, and how many are waiting."""
    check_today(today)
    user_id = current_user_id()
    with connect() as conn:
        picked = pick(conn, user_id, today, skip)
        game_id = picked.pop("game_id")
        return {**picked, "exercise": load(conn, user_id, game_id) if game_id else None}


@router.get("/api/playout/{game_id}")
def playout(game_id: int):
    with connect() as conn:
        found = load(conn, current_user_id(), game_id)
    if found is None:
        raise HTTPException(404, "There's no position to play out in this game.")
    return found


@router.post("/api/playout/{game_id}/move")
async def answer_move(game_id: int, body: PlayedMove):
    """Judges the user's last move and answers it, or says how it ended and saves that."""
    board = body.board()
    mine = not board.turn
    if len(body.moves) < body.ply or mine != (body.ply % 2 == 1):
        raise HTTPException(422, "It isn't Stockfish's turn.")

    reply, best = None, None
    ended = ended_by_rule(board)
    if ended:
        cp, mate = (None, 0) if ended == "checkmate" else (0, None)
        found = score_values(cp, mate, board.turn, chess.WHITE)
    else:
        found = await search(board)
    win = found["win"] if mine == chess.WHITE else 100 - found["win"]

    if not ended:
        ended = ended_by_eval([*body.wins, win])
    if not ended:
        line = found["lines"][0]["line"]
        reply, best = line[0], line[1] if len(line) > 1 else None
        board.push_uci(reply)
        ended = ended_by_rule(board)
        if ended == "checkmate":
            ended = "checkmated"
        body.moves.append(reply)
    over = None
    if ended:
        converted = ended in CONVERTED
        next_due = await run_in_threadpool(save, game_id, body, ended, converted)
        over = {"ended": ended, "converted": converted, "next_due": next_due}
    return {
        "eval": {name: found[name] for name in ("cp", "mate", "win")},  # White's side
        "label": label_for(max(0.0, body.wins[-1] - win)),
        "reply": reply,
        "best": best,  # the user's best move after the reply. Only shown at the end
        "over": over,
    }


@router.post("/api/playout/{game_id}/resign")
def resign(game_id: int, body: Played):
    body.board()
    next_due = save(game_id, body, "resigned", False)
    return {"ended": "resigned", "converted": False, "next_due": next_due}
