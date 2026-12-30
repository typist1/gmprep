"""Which endgames there are, and when each one comes back."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from psycopg import Connection

from ...db import connect
from ...errors import NotFound
from ...shared import Day, Step
from ..puzzles import TIME_LEFT
from ..repertoire.lines import FIRST_FIELDS
from .tablebase import MOST_PIECES, WORTH, look_up
from .theory import BY_KEY, THEORY

SIZE = 3  # a session, about 5 minutes
SESSION_EVERY = 7  # days
DAYS = (7, 30, 90)  # the rest after each time in a row that the result was kept

# My moves that Stockfish didn't like, with few enough pieces. All 10 results given away in the
# first 300 games were even blunders, so the tablebase isn't asked about the good ones.
SLIPS = f"""
select g.id as game_id, g.white, g.black, g.time_class, g.date_played, ug.color,
  m.ply, m.uci, {FIRST_FIELDS} as position, {TIME_LEFT} as time_left,
  (select uci from public.moves p where p.game_id = g.id and p.ply = m.ply - 1) as last_move,
  tb.answer
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
left join public.tablebase_positions tb on tb.position = {FIRST_FIELDS}
where ug.user_id = %s and m.label <> 'good' and split_part(m.fen_before, ' ', 3) = '-'
  and length(regexp_replace(split_part(m.fen_before, ' ', 1), '[^a-zA-Z]', '', 'g'))
    <= {MOST_PIECES}
order by g.date_played desc nulls last, g.id desc, m.ply
"""


@dataclass
class Exercise:
    """`start` is where it starts and `ply` the move it starts at. `about` is for the page."""

    key: str
    position: str
    goal: str
    ply: int
    about: dict
    played: str | None = None  # what the user played there in the game. Gives a wrong move away
    idea: str | None = None  # gives the answer away


def known_ones() -> list[Exercise]:
    return [
        Exercise(
            known.key, known.position, known.goal, 1 if known.position.split()[1] == "w" else 2,
            {"name": known.name, "group": known.group}, idea=known.idea,
        )
        for known in THEORY
    ]


def own_ones(conn: Connection, user_id: UUID) -> tuple[list[Exercise], list[str]]:
    """The first time the result was given away in each of the user's games, newest first, and
    the positions the tablebase has to be asked about to be sure."""
    found, unsure = {}, []
    waiting = set()  # games where an earlier move isn't checked yet
    for row in conn.execute(SLIPS, (user_id,)):
        game = row["game_id"]
        if game in found or game in waiting:
            continue
        answer = row.pop("answer")
        if answer is None:
            waiting.add(game)
            unsure.append(row["position"])
            continue
        if answer["result"] is None:
            continue
        got = next(move["result"] for move in answer["moves"] if move["uci"] == row["uci"])
        if WORTH[got] < WORTH[answer["result"]]:
            position, played, ply = row.pop("position"), row.pop("uci"), row.pop("ply")
            found[game] = Exercise(f"{game}-{ply}", position, answer["result"], ply, row, played)
    return list(found.values()), unsure


@dataclass
class Memory:
    due: date | None = None  # None until it's tried
    streak: int = 0
    last: date | None = None
    kept: bool | None = None  # how the last try went


def remember(tries: list[dict]) -> Memory:
    """Tries before it's due change nothing about when it comes back. `tries` is oldest first."""
    memory = Memory()
    for row in tries:
        if memory.due is None or row["day"] >= memory.due:
            rest = DAYS[min(memory.streak, len(DAYS) - 1)] if row["kept"] else 1
            memory.streak = memory.streak + 1 if row["kept"] else 0
            memory.due = row["day"] + timedelta(rest)
        memory.last, memory.kept = row["day"], row["kept"]
    return memory


def memories(conn: Connection, user_id: UUID) -> dict[str, Memory]:
    """By starting position. The ones never tried are due None."""
    tries = defaultdict(list)
    for row in conn.execute(
        "select position, day, kept from public.endgame_tries where user_id = %s order by day",
        (user_id,),
    ):
        tries[row["position"]].append(row)
    return defaultdict(Memory, {at: remember(rows) for at, rows in tries.items()})


def waiting(exercises: list[Exercise], known: dict[str, Memory], today: date) -> list[Exercise]:
    """What to play now: due ones, the least known first, then the new ones in order."""
    due = [each for each in exercises if (at := known[each.position].due) and at <= today]
    due.sort(key=lambda each: (known[each.position].streak, known[each.position].due))
    return due + [each for each in exercises if known[each.position].due is None]


def save(
    conn: Connection, user_id: UUID, position: str, today: date, kept: bool, moves: list[str]
) -> date:
    """Only the first try of a day counts. Returns the day it comes back."""
    conn.execute(
        "insert into public.endgame_tries (user_id, position, day, kept, moves)"
        " values (%s, %s, %s, %s, %s) on conflict do nothing",
        (user_id, position, today, kept, moves),
    )
    return memories(conn, user_id)[position].due


def progress(known: dict[str, Memory], left: int, today: date) -> dict:
    """Endgames played anywhere today count, so there can be more than the session asks for."""
    done = sum(memory.last == today for memory in known.values())
    return {"done": min(SIZE, done), "total": min(SIZE, done + left)}


def step(conn: Connection, user_id: UUID, day: Day) -> Step:
    """A few once a week, for a user who has started with them. Most aren't from their games,
    so they never come up by themselves. `training.fit` makes room for them."""
    known = memories(conn, user_id)
    before = conn.execute(
        "select max(day) as day from public.endgame_tries where user_id = %s and day < %s",
        (user_id, day.today),
    ).fetchone()["day"]
    if before is None:
        return Step("endgames", 0, 0)
    exercises = own_ones(conn, user_id)[0] + known_ones()
    found = progress(known, len(waiting(exercises, known, day.today)), day.today)
    if day.today - before < timedelta(SESSION_EVERY) and found["done"] < SIZE:
        return Step("endgames", 0, 0)
    return Step("endgames", **found)


def load(conn: Connection, user_id: UUID, key: str) -> Exercise:
    exercises = known_ones() if key in BY_KEY else own_ones(conn, user_id)[0]
    for exercise in exercises:
        if exercise.key == key:
            return exercise
    raise NotFound("That endgame isn't there anymore.")


def for_page(exercise: Exercise) -> dict:
    """Nothing that gives the answer away."""
    return {
        "key": exercise.key, "goal": exercise.goal, "ply": exercise.ply,
        "color": "white" if exercise.ply % 2 else "black",
        "fen": f"{exercise.position} 0 {(exercise.ply + 1) // 2}",
        **exercise.about,
    }


def page(conn: Connection, user_id: UUID, day: Day) -> dict:
    """All of them with how they went, the one to play next, and how many positions from the
    user's games still have to be looked up."""
    mine, unsure = own_ones(conn, user_id)
    known = memories(conn, user_id)
    exercises = mine + known_ones()
    left = waiting(exercises, known, day.today)
    rows = []
    for exercise in exercises:
        memory = known[exercise.position]
        rows.append({**for_page(exercise), "next_due": memory.due, "kept": memory.kept})
    return {
        "endgames": rows,
        "next": left[0].key if left else None,
        "to_check": len(unsure),
        "session": progress(known, len(left), day.today),
    }


def check_one(user_id: UUID) -> int:
    """Looks up one more position from the user's games, and says how many are left. No
    database connection stays open while Lichess is thinking."""
    def unsure() -> list[str]:
        with connect() as conn:
            return own_ones(conn, user_id)[1]

    if left := unsure():
        look_up(left[0])
        left = unsure()  # the same game can have another one
    return len(left)
