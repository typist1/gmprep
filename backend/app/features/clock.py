"""Decide now: positions the user once thought long about, with only a few seconds to choose.

Nothing here touches the puzzle schedule. The reasons are in docs/features/clock.md.
"""

from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from psycopg import Connection
from pydantic import BaseModel, Field

from ..analysis.judging import judge_move
from ..config import current_user_id, first_depth, second_depth
from ..db import connect
from ..shared import Day, Step, UciMove, live, user_day
from .puzzles import TIME_LEFT, moves_before

router = APIRouter()

SIZE = 10  # positions in one round, about 5 minutes
SESSION_EVERY = 3  # days

# Parts of the starting time, so 3+2 gives 20 seconds and 15 seconds.
LONG_THINK = 9
LIMIT = 12

# Never chosen by how the move turned out. Otherwise comparing with the game isn't fair.
# Games that start with under a minute are left out: their limit is only mouse speed.
FOUND = f"""
select m.id, g.id as game_id, g.white, g.black, g.white_rating, g.black_rating, g.time_class,
  g.date_played, m.ply, m.color, m.san, m.uci, m.fen_before, m.time_spent, m.label,
  m.cp_before, m.mate_before, m.win_before, m.cp_after, m.mate_after, m.win_after, m.win_lost,
  m.best_move, mi.top_moves, mi.punishing_line, before.uci as last_move,
  before.fen_before as fen_earlier, {TIME_LEFT} as time_left,
  g.base_time::real / {LIMIT} as seconds, t.move_id is not null as tried
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
join public.moves before on before.game_id = g.id and before.ply = m.ply - 1
left join public.mistakes mi on mi.move_id = m.id
left join public.clock_tries t on t.move_id = m.id and t.user_id = ug.user_id
where ug.user_id = %(user_id)s and g.status in ('first', 'second')
  and g.time_class <> 'daily' and g.base_time >= 60
  and m.time_spent >= g.base_time::real / {LONG_THINK}
  and m.win_before between 10 and 90 and m.label is not null and m.best_move is not null
"""

# Safe to send before the user answers.
QUESTION = (
    "id white black white_rating black_rating time_class date_played color fen_before"
    " fen_earlier last_move time_left time_spent seconds"
).split()
ANSWER = "game_id ply san uci label win_lost cp_after mate_after".split()

# One kind of game at a time, the one with the most positions left.
LEFT = f"""
select time_class, count(*)::int as count from ({FOUND}) as found where not tried
group by time_class order by count desc, time_class limit 1
"""

ROUND = f"""
select * from ({FOUND}) as found where not tried and time_class = %(time_class)s
order by random() limit {SIZE}
"""

SO_FAR = f"""
select count(*)::int as tried, count(*) filter (where t.good)::int as good,
  count(*) filter (where m.label = 'good')::int as good_in_game
from public.clock_tries t
join public.moves m on m.id = t.move_id
join public.games g on g.id = m.game_id
where t.user_id = %(user_id)s and g.time_class = %(time_class)s
"""

# Tries today, and the last day before it with a whole round.
ROUND_DAYS = f"""
with days as (
  select (tried_at at time zone %(zone)s)::date as day, count(*)::int as tries
  from public.clock_tries where user_id = %(user_id)s group by day
)
select coalesce(max(tries) filter (where day = %(today)s), 0) as today,
  max(day) filter (where day < %(today)s and tries >= {SIZE}) as last
from days
"""


def positions_left(conn: Connection, user_id: UUID) -> dict:
    left = conn.execute(LEFT, {"user_id": user_id}).fetchone()
    return left or {"time_class": None, "count": 0}


def load(conn: Connection, user_id: UUID, move_id: int) -> dict:
    found = conn.execute(
        f"select * from ({FOUND}) as found where id = %(id)s", {"user_id": user_id, "id": move_id}
    ).fetchone()
    if found is None:
        raise HTTPException(404, "That position isn't there anymore.")
    return {**found, "moves_before": moves_before(conn, found)}


def best_lines(found: dict) -> list[dict]:
    """Pass 2 only looked at mistakes. For the others there's just the best move."""
    return found["top_moves"] or [{
        "move": found["best_move"], "line": [found["best_move"]],
        "cp": found["cp_before"], "mate": found["mate_before"], "win": found["win_before"],
    }]


async def judge(found: dict, move: str) -> dict:
    """Like a puzzle answer, except that the game's own move can be right."""
    if move == found["uci"]:
        good, win = found["label"] == "good", found["win_after"]
        return {
            "correct": good,
            "is_best": move == found["best_move"],
            "is_original": True,
            "label": None if good else found["label"],
            "cp": found["cp_after"],
            "mate": found["mate_after"],
            "win": win if found["color"] == "white" else 100 - win,
            "reply": found["punishing_line"] or [],
        }
    depth = second_depth() if found["top_moves"] else first_depth()
    return await judge_move(live, {**found, "top_moves": best_lines(found)}, move, depth)


def save(
    conn: Connection, user_id: UUID, move_id: int, move: str | None, good: bool, seconds: float
) -> None:
    """Only the first try counts."""
    conn.execute(
        "insert into public.clock_tries (user_id, move_id, move_tried, good, seconds)"
        " values (%s, %s, %s, %s, %s) on conflict do nothing",
        (user_id, move_id, move, good, seconds),
    )


def step(conn: Connection, user_id: UUID, day: Day) -> Step:
    """A round every few days. `training.fit` makes room for it."""
    values = {"user_id": user_id, "today": day.today, "zone": day.zone}
    found = conn.execute(ROUND_DAYS, values).fetchone()
    if found["today"] >= SIZE:
        return Step("clock", SIZE, SIZE)
    rested = found["last"] is None or day.today - found["last"] >= timedelta(SESSION_EVERY)
    if not rested or found["today"] + positions_left(conn, user_id)["count"] < SIZE:
        return Step("clock", 0, 0)
    return Step("clock", found["today"], SIZE)


@router.get("/api/clock")
def next_round(day: Annotated[Day, Depends(user_day)]):
    """The positions of a new round, without anything about how they went."""
    user_id = current_user_id()
    with connect() as conn:
        left = positions_left(conn, user_id)
        values = {"user_id": user_id, "time_class": left["time_class"]}
        positions = conn.execute(ROUND, values).fetchall()
        done = conn.execute(
            ROUND_DAYS, {"user_id": user_id, "today": day.today, "zone": day.zone}
        ).fetchone()["today"]
    return {
        "positions": [{name: found[name] for name in QUESTION} for found in positions],
        "size": SIZE,
        "done_today": done,
        "left": left["count"],
    }


@router.get("/api/clock/so-far/{time_class}")
def so_far(time_class: str):
    """Every try in this kind of game, next to what the user played in those games."""
    with connect() as conn:
        values = {"user_id": current_user_id(), "time_class": time_class}
        return conn.execute(SO_FAR, values).fetchone()


class Choice(BaseModel):
    move: UciMove | None  # None = the time ran out
    seconds: float = Field(ge=0)


@router.post("/api/clock/{move_id}")
async def choose(move_id: int, body: Choice):
    """Judges the choice, saves it and gives the answer."""
    user_id = current_user_id()

    def find():
        with connect() as conn:
            return load(conn, user_id, move_id)

    found = await run_in_threadpool(find)
    judgement = await judge(found, body.move) if body.move else None

    def keep():
        with connect() as conn:
            good = bool(judgement and judgement["correct"])
            save(conn, user_id, move_id, body.move, good, body.seconds)

    await run_in_threadpool(keep)
    return {
        "judgement": judgement,
        "answer": {name: found[name] for name in ANSWER} | {"best": best_lines(found)[0]},
    }
