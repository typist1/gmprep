"""The hard positions the worker found: which one comes next, and how the user's tries went."""

from uuid import UUID

from psycopg import Connection

from ...errors import NotFound
from ..games import moves_before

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
  g.date_played, m.ply, m.color, m.san, m.uci, m.label, m.win_lost, m.fen_before,
  before.uci as last_move, h.top_moves
{FOUND} and m.id = %(id)s
"""

# Safe to send before the user answers. The clock isn't in it: low time hints at a mistake.
QUESTION = (
    "id white black white_rating black_rating time_class date_played color fen_before last_move"
).split()

ANSWER = "game_id ply san uci label win_lost top_moves".split()

SAVE = """
insert into public.calculations
  (user_id, move_id, candidates, line, verdict, found, held, seconds)
values (%(user_id)s, %(move_id)s, %(candidates)s, %(line)s, %(verdict)s, %(found)s, %(held)s,
  %(seconds)s)
on conflict do nothing
"""


def load(conn: Connection, user_id: UUID, move_id: int) -> dict:
    found = conn.execute(LOAD, {"user_id": user_id, "id": move_id}).fetchone()
    if found is None:
        raise NotFound("That position isn't there anymore.")
    before = moves_before(conn, found["game_id"], found["ply"])
    return {**found, "moves_before": before}


def question(found: dict) -> dict:
    return {name: found[name] for name in QUESTION}


def answer(found: dict) -> dict:
    return {name: found[name] for name in ANSWER}


def next_one(conn: Connection, user_id: UUID) -> dict:
    """A random position the user hasn't seen the answer to, and how it went so far."""
    counts = conn.execute(COUNTS, {"user_id": user_id}).fetchone()
    move_id = counts.pop("id")
    position = question(load(conn, user_id, move_id)) if move_id else None
    return {**counts, "position": position}


def save(
    conn: Connection, user_id: UUID, move_id: int, candidates: list[str], line: list[str],
    verdict: str | None, seconds: float, result: dict | None,
) -> None:
    """Only the first try counts. `result` is None if the user only wanted the answer."""
    conn.execute(SAVE, {
        "user_id": user_id, "move_id": move_id, "candidates": candidates, "line": line,
        "verdict": verdict, "seconds": seconds, "found": bool(result and result["found"]),
        "held": bool(result and result["held"]),
    })
