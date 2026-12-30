"""Which puzzle comes next, out of all of them or the ones a filter asks for."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from functools import partial
from uuid import UUID

from psycopg import Connection

from ...analysis import clarity, motifs

# Every mistake of this user that is a puzzle, from the side they played.
MINE = """
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
join public.mistakes mi on mi.move_id = m.id and mi.is_puzzle
left join public.puzzle_progress pp on pp.mistake_id = mi.id and pp.user_id = ug.user_id
where ug.user_id = %(user_id)s
"""

# The clock before the move: this player's previous one, or the starting time.
TIME_LEFT = """case when m.ply > 2
    then (select clock_seconds from public.moves p where p.game_id = g.id and p.ply = m.ply - 2)
    when m.clock_seconds is not null then g.base_time
  end"""

# What "Practice these" can ask for by name, as conditions on MINE. The time limits
# depend on the time control. Daily games have no clocks, so they never match those.
PRACTICE = {
    "low-time": f"""{TIME_LEFT} < case g.time_class when 'bullet' then 20 when 'blitz' then 60
  when 'rapid' then 120 when 'classical' then 300 end""",
    "long-think": """m.time_spent >= case g.time_class when 'bullet' then 3 when 'blitz' then 8
  when 'rapid' then 20 when 'classical' then 60 end""",
    "chances": """exists (select 1 from public.moves p where p.game_id = g.id
  and p.ply = m.ply - 1 and p.label in ('mistake', 'blunder'))""",
    "ahead": "m.win_before >= 70",
    "behind": "m.win_before <= 30",
    "opening": "m.phase = 'opening'",
    "middlegame": "m.phase = 'middlegame'",
    "endgame": "m.phase = 'endgame'",
}

# Names worked out in Python instead: each gives the matching mistake ids.
PRACTICE_IDS: dict[str, Callable[[Connection, UUID], list[int]]] = {
    "obvious": lambda conn, user_id: clarity.ids_of(conn, user_id, "obvious"),
    "subtle": lambda conn, user_id: clarity.ids_of(conn, user_id, "subtle"),
} | {family: partial(motifs.ids_of, family=family) for family in motifs.FAMILIES}


@dataclass(frozen=True)
class PuzzleFilter:
    """Which puzzles to serve. Everything set has to match."""

    practice: str | None = None
    time_class: str | None = None
    color: str | None = None
    since: date | None = None
    position: str | None = None  # first four FEN fields, reached at or before the puzzle
    max_ply: int | None = None

    def known(self) -> bool:
        return self.practice is None or self.practice in PRACTICE or self.practice in PRACTICE_IDS

    def where(self, conn: Connection, user_id: UUID) -> tuple[str, dict]:
        """Conditions to add to MINE, and their values."""
        parts, values = [], {}
        if self.practice in PRACTICE:
            parts.append(f"({PRACTICE[self.practice]})")
        elif self.practice:
            parts.append("mi.id = any(%(practice_ids)s)")
            values["practice_ids"] = PRACTICE_IDS[self.practice](conn, user_id)
        simple = {
            "time_class": "g.time_class = %(time_class)s",
            "color": "ug.color = %(color)s",
            "since": "g.date_played >= %(since)s",
            "max_ply": "m.ply <= %(max_ply)s",
            "position": """exists (select 1 from public.moves p where p.game_id = g.id
  and p.ply <= m.ply and starts_with(p.fen_before, %(position)s || ' '))""",
        }
        for name, condition in simple.items():
            if getattr(self, name) is not None:
                parts.append(condition)
                values[name] = getattr(self, name)
        return "".join(f" and {part}" for part in parts), values


PICK = f"""
with mine as (select mi.id, pp.next_due {MINE} {{where}})
select count(*)::int as total,
  count(*) filter (where next_due <= %(today)s)::int as due,
  count(*) filter (where next_due is null)::int as fresh,
  min(next_due) filter (where next_due > %(today)s) as next_due,
  (select id from mine where next_due is null or next_due <= %(today)s
   order by next_due is null, random() limit 1) as id
from mine
"""


def pick(
    conn: Connection, user_id: UUID, today: date, only: PuzzleFilter = PuzzleFilter()
) -> dict:
    """The next puzzle's id, or None if nothing is due or new, and what is left.
    With a filter, all of it is about the matching puzzles."""
    where, values = only.where(conn, user_id)
    values |= {"user_id": user_id, "today": today}
    return conn.execute(PICK.format(where=where), values).fetchone()
