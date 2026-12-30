"""Today's practice session: its steps, what is done, and the order of its puzzles.

Nothing is stored for it. The steps come from what the puzzles and reviews already save.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from psycopg import Connection

from ..config import current_user_id
from ..db import MOST_IDLE, connect
from ..shared import Day, Step, user_day
from ..store import OUTCOME
from . import (
    clock,
    drills,
    endgames,
    playout,
    puzzles,
)

router = APIRouter()

SIZE = 8  # puzzles a day, about 10 minutes

# A puzzle's last counted day is next_due - interval_days, because record() always sets
# them together. Attempts can't tell: hints and shown answers don't save one.
# Due puzzles come first, missed ones before known ones. Then the worst move of each game,
# newest game first, so the new ones are big, fresh and from different games.
PUZZLES = f"""
with mine as (
  select mi.id, pp.next_due, pp.interval_days, g.date_played,
    row_number() over (partition by g.id order by m.win_lost desc, m.ply) as place
  {puzzles.MINE}
)
select count(*)::int as total,
  count(*) filter (where next_due <= %(today)s)::int as due,
  count(*) filter (where next_due is null)::int as fresh,
  count(*) filter (where next_due <= %(tomorrow)s)::int as due_tomorrow,
  min(next_due) filter (where next_due > %(today)s) as next_due,
  (select count(*) from public.puzzle_progress
   where user_id = %(user_id)s and next_due - interval_days = %(today)s)::int as done,
  (select id from mine where next_due is null or next_due <= %(today)s
   order by next_due is null, interval_days, next_due, place, date_played desc nulls last, id
   limit 1) as id
from mine
"""

# A lost game reviewed today, or else the newest one that is ready for it.
LOST_GAME = f"""
select g.id, g.white, g.black, g.date_played, ug.color, ug.reviewed_at is not null as reviewed
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %(user_id)s and {OUTCOME} = 'lost'
  and ((ug.reviewed_at is null and g.status = 'second')
    or (ug.reviewed_at at time zone %(zone)s)::date = %(today)s)
order by ug.reviewed_at desc nulls last, g.date_played desc nulls last, g.id desc
limit 1
"""

# When the user practiced, for the streak. Only what is never overwritten by later practice.
PRACTICED = [
    "select attempted_at as at from public.attempts where user_id = %(user_id)s",
    "select reviewed_at from public.user_games where user_id = %(user_id)s",
    "select played_at from public.playouts where user_id = %(user_id)s",
    "select tried_at from public.drill_tries where user_id = %(user_id)s",
    "select tried_at from public.clock_tries where user_id = %(user_id)s",
    "select tried_at from public.endgame_tries where user_id = %(user_id)s",
    "select tried_at from public.spot_tries where user_id = %(user_id)s",
    "select tried_at from public.calculations where user_id = %(user_id)s",
]
PRACTICED_DAYS = f"""
select distinct (at at time zone %(zone)s)::date as day
from ({" union all ".join(PRACTICED)}) as practiced
where at is not null order by day desc
"""


def todays_puzzles(conn: Connection, user_id: UUID, day: Day) -> dict:
    """How many puzzles there are, how many count for today, and the next one's id."""
    values = {"user_id": user_id, "today": day.today, "tomorrow": day.today + timedelta(1)}
    return conn.execute(PUZZLES, values).fetchone()


def progress(found: dict) -> dict:
    """Puzzles done anywhere count, so there can be more than the session asks for."""
    ready = found["due"] + found["fresh"]
    return {"done": min(SIZE, found["done"]), "total": min(SIZE, found["done"] + ready)}


def puzzle_step(conn: Connection, user_id: UUID, day: Day) -> Step:
    found = todays_puzzles(conn, user_id, day)
    about = {
        "next_due": found["next_due"],
        "due_tomorrow": min(SIZE, found["due_tomorrow"]),
        "tomorrow": min(SIZE, found["due_tomorrow"] + found["fresh"]),
    }
    return Step("puzzles", **progress(found), about=about)


def review_step(conn: Connection, user_id: UUID, day: Day) -> Step:
    values = {"user_id": user_id, "today": day.today, "zone": day.zone}
    game = conn.execute(LOST_GAME, values).fetchone()
    if game is None:
        return Step("review", 0, 0)
    return Step("review", int(game.pop("reviewed")), 1, {"game": game})


# Today's session, in order. Features add their own here.
STEPS: list[Callable[[Connection, UUID, Day], Step]] = [
    puzzle_step,
    drills.step,
    playout.step,
    clock.step,
    endgames.step,
    review_step,
]


# These take about the same time, so there's only room for one of them.
TAKE_TURNS = ("playout", "clock", "endgames", "review")


def fit(steps: list[Step]) -> list[Step]:
    """Keeps the session around 15 minutes: the first of TAKE_TURNS that has something
    today takes the place of the others, unless they're already done."""
    kept, room = [], True
    for step in steps:
        done = 0 < step.total <= step.done
        if step.key in TAKE_TURNS and not room and not done:
            continue
        if step.key in TAKE_TURNS and step.total:
            room = False
        kept.append(step)
    return kept


def streak(days: list[date], today: date) -> int:
    """Days practiced in a row, newest first. Today only counts once it has practice."""
    count = 0
    expected = today if today in days else today - timedelta(1)
    for day in days:
        if day == expected:
            count += 1
            expected -= timedelta(1)
    return count


def practiced_days(conn: Connection, user_id: UUID, day: Day) -> list[date]:
    rows = conn.execute(PRACTICED_DAYS, {"user_id": user_id, "zone": day.zone})
    return [row["day"] for row in rows]


# The steps mostly wait for the database, so they do it side by side. No more than db.py
# keeps open, or some would have to connect again every time.
_side_by_side = ThreadPoolExecutor(MOST_IDLE, thread_name_prefix="training")


@router.get("/api/training")
def session(day: Annotated[Day, Depends(user_day)]):
    user_id = current_user_id()

    def ask(what: Callable):
        with connect() as conn:
            return what(conn, user_id, day)

    *steps, days = _side_by_side.map(ask, [*STEPS, practiced_days])
    return {"steps": fit(steps), "streak": streak(days, day.today)}


@router.get("/api/training/puzzle")
def session_puzzle(day: Annotated[Day, Depends(user_day)]):
    """Like /api/puzzles/next, but in the session's order. It ends when the step is done."""
    user_id = current_user_id()
    with connect() as conn:
        found = todays_puzzles(conn, user_id, day)
        step = progress(found)
        puzzle = None
        if step["done"] < step["total"]:
            puzzle = puzzles.question(puzzles.load(conn, user_id, found["id"]))
    counts = {name: found[name] for name in ("total", "due", "fresh", "next_due")}
    return {**counts, "puzzle": puzzle, "session": step}
