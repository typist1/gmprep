"""Picks puzzles and remembers how they went. Dates are the user's own calendar days."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial
from uuid import UUID

from psycopg import Connection

from ..analysis import clarity, motifs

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


def pick(
    conn: Connection, user_id: UUID, today: date, only: PuzzleFilter = PuzzleFilter()
) -> dict:
    """The next puzzle's id, or None if nothing is due or new, and what is left.
    With a filter, all of it is about the matching puzzles."""
    where, values = only.where(conn, user_id)
    values |= {"user_id": user_id, "today": today}
    return conn.execute(PICK.format(where=where), values).fetchone()


def load(conn: Connection, user_id: UUID, puzzle_id: int) -> dict | None:
    """Everything about a puzzle, answer included. Send only question() or answer()."""
    return conn.execute(PUZZLE, {"user_id": user_id, "id": puzzle_id}).fetchone()


def question(puzzle: dict) -> dict:
    return {name: puzzle[name] for name in QUESTION}


def moves_before(conn: Connection, puzzle: dict) -> list[str]:
    rows = conn.execute(
        "select uci from public.moves where game_id = %s and ply < %s order by ply",
        (puzzle["game_id"], puzzle["ply"]),
    )
    return [row["uci"] for row in rows]


def answer(conn: Connection, puzzle: dict) -> dict:
    return {
        "game_id": puzzle["game_id"],
        "moves_before": moves_before(conn, puzzle),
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
