"""Calculate. The logic is in `app/features/calculate/`."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from psycopg import Connection
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..features.calculate import grading
from ..features.puzzles import moves_before
from ..shared import UciMove, live

router = APIRouter()

MOST_CANDIDATES = 8
MOST_PLIES = 12

FOUND = """
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
join public.hard_positions h on h.move_id = m.id
join public.moves before on before.game_id = g.id and before.ply = m.ply - 1
left join public.calculations c on c.move_id = m.id and c.user_id = ug.user_id
where ug.user_id = %(user_id)s
"""

# A puzzle they tried already showed them the answer.
NEW = f"""
{FOUND} and c.move_id is null and not exists (
  select 1 from public.puzzle_progress pp join public.mistakes mi on mi.id = pp.mistake_id
  where mi.move_id = m.id and pp.user_id = ug.user_id)
"""

COUNTS = f"""
select (select count(*) {NEW})::int as left,
  (select count(*) from public.calculations where user_id = %(user_id)s)::int as tried,
  (select count(*) from public.calculations where user_id = %(user_id)s and found)::int as found,
  (select count(*) from public.calculations where user_id = %(user_id)s and held)::int as held,
  (select count(*) from public.user_games ug join public.games g on g.id = ug.game_id
    where ug.user_id = %(user_id)s and g.status in ('pending', 'first', 'second')
      and not exists (select 1 from public.hard_searches s
        where s.game_id = g.id and s.color = ug.color))::int as unsearched,
  (select m.id {NEW} order by random() limit 1) as id
"""

LOAD = f"""
select m.id, g.id as game_id, g.white, g.black, g.white_rating, g.black_rating, g.time_class,
  g.date_played, m.ply, m.color, m.san, m.uci, m.label, m.win_lost, m.fen_before, before.uci as last_move,
  h.top_moves
{FOUND} and m.id = %(id)s
"""

# Safe to send before the user answers. The clock isn't in it: low time hints at a mistake.
QUESTION = (
    "id white black white_rating black_rating time_class date_played color fen_before last_move"
).split()
ANSWER = "game_id ply san uci label win_lost top_moves".split()


def load(conn: Connection, user_id: UUID, move_id: int) -> dict:
    found = conn.execute(LOAD, {"user_id": user_id, "id": move_id}).fetchone()
    if found is None:
        raise HTTPException(404, "That position isn't there anymore.")
    return found


def question(found: dict) -> dict:
    return {name: found[name] for name in QUESTION}


@router.get("/api/calculate")
def next_position():
    """A random position the user hasn't seen the answer to, and how it went so far."""
    user_id = current_user_id()
    with connect() as conn:
        counts = conn.execute(COUNTS, {"user_id": user_id}).fetchone()
        move_id = counts.pop("id")
        position = question(load(conn, user_id, move_id)) if move_id else None
    return {**counts, "position": position}


@router.get("/api/calculate/{move_id}")
def one_position(move_id: int):
    with connect() as conn:
        return question(load(conn, current_user_id(), move_id))


class Written(BaseModel):
    """What the user worked out. Without a line they only want the answer."""

    candidates: list[UciMove] = Field([], max_length=MOST_CANDIDATES)
    line: list[UciMove] = Field([], max_length=MOST_PLIES)
    verdict: Literal["winning", "better", "even", "worse", "losing"] | None = None
    seconds: float = Field(ge=0)


SAVE = """
insert into public.calculations
  (user_id, move_id, candidates, line, verdict, found, held, seconds)
values (%(user_id)s, %(move_id)s, %(candidates)s, %(line)s, %(verdict)s, %(found)s, %(held)s,
  %(seconds)s)
on conflict do nothing
"""


@router.post("/api/calculate/{move_id}")
async def check_line(move_id: int, body: Written):
    """Grades the line, saves the first try and gives the answer."""
    if bool(body.line) != bool(body.verdict):
        raise HTTPException(422, "Write down a line and who is better at the end of it.")
    user_id = current_user_id()

    def find():
        with connect() as conn:
            found = load(conn, user_id, move_id)
            return found, moves_before(conn, found)

    found, before = await run_in_threadpool(find)
    result = None
    if body.line:
        result = await grading.grade(live, before, found["top_moves"], body.line)
        win = result.pop("end_win")
        result["agrees"] = result["held"] and grading.agrees(body.verdict, win)
        result["missed"] = grading.missed(
            found["top_moves"], [*body.candidates, body.line[0]]
        )

    def keep():
        with connect() as conn:
            conn.execute(SAVE, {
                "user_id": user_id, "move_id": move_id, "candidates": body.candidates,
                "line": body.line, "verdict": body.verdict, "seconds": body.seconds,
                "found": bool(result and result["found"]),
                "held": bool(result and result["held"]),
            })

    await run_in_threadpool(keep)
    return {"result": result, "answer": {name: found[name] for name in ANSWER}}
