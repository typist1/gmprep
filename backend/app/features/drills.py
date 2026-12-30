"""Asks the moves of the repertoire along their lines, spaced out over time.

When a move comes back is worked out from its whole history, never stored. The history is
the first try of each day here, plus every game that reached the position.
See docs/features/drills.md for the numbers behind the limits.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..shared import Color, Day, Step, UciMove, user_day
from .openings import MAX_PLY, family_of
from .repertoire import cards_of
from .repertoire.lines import FIRST_FIELDS, START, Lines, after_move, replies
from .repertoire.lines import load as load_saved

router = APIRouter()

SIZE = 10  # moves at a time, about 2 minutes
NEW = 5  # moves a day that I never played right before
DAYS = (3, 7, 21, 60, 180)  # the rest after each right answer in a row

# Games without a date can't be put in order. In daily games I can look my moves up.
GAMES = f"""
select {FIRST_FIELDS} as position, m.game_id, m.ply, m.uci, m.san, m.label, m.best_move,
  g.date_played as at, (g.date_played at time zone %(zone)s)::date as day,
  g.date_played is not null and g.time_class is distinct from 'daily' as counts
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
where ug.user_id = %(user_id)s and m.ply <= {MAX_PLY} and {FIRST_FIELDS} = any(%(positions)s)
order by g.date_played, m.game_id, m.ply
"""

TRIES = """
select position, move, day, played, tried_at as at from public.drill_tries
where user_id = %(user_id)s and position = any(%(positions)s)
"""

# The first try of the day is the one that counts, so later ones change nothing.
SAVE = """
insert into public.drill_tries (user_id, position, move, day, played)
values (%s, %s, %s, %s, %s) on conflict do nothing
"""


# --- When a move comes back ---


@dataclass(frozen=True)
class Event:
    """One time the move was asked for, by a drill or by a game."""

    at: datetime
    day: date
    right: bool
    in_game: bool


@dataclass
class Memory:
    """How well a move is known. `due` is None until there is something to go by."""

    due: date | None = None
    streak: int = 0
    fresh: bool = True  # never played right, and never drilled
    learned: date | None = None  # the day a drill first showed it
    tried: date | None = None  # the last day it was drilled


def remember(events: list[Event]) -> Memory:
    """A right move only counts once it's due, so 20 games in a day are one review.
    A wrong one always counts."""
    memory = Memory()
    for event in sorted(events, key=lambda event: event.at):
        shown = memory.fresh and not event.in_game
        if shown:
            memory.learned = event.day
        if not event.right:
            memory.streak = 0
            # After a game it's asked the same day. A drill has already gone over it.
            memory.due = event.day if event.in_game else event.day + timedelta(1)
        elif shown:  # repeating what was just shown proves little
            memory.due = event.day + timedelta(1)
        elif memory.due is None or event.day >= memory.due:
            rest = DAYS[min(memory.streak, len(DAYS) - 1)]
            memory.streak += 1
            memory.due = event.day + timedelta(rest)
        if event.right or not event.in_game:
            memory.fresh = False
        if not event.in_game:
            memory.tried = event.day
    return memory


def load_games(conn: Connection, user_id: UUID, day: Day, positions: list[str]) -> dict:
    """What the user played in each position, oldest game first."""
    games = defaultdict(list)
    values = {"user_id": user_id, "zone": day.zone, "positions": positions}
    for row in conn.execute(GAMES, values):
        games[row["position"]].append(row)
    return games


def memories(
    conn: Connection, user_id: UUID, moves: dict[str, str], games: dict
) -> dict[str, Memory]:
    """How well each of these moves is known, by position."""
    events = defaultdict(list)
    for position, move in moves.items():
        events[position] = [
            Event(row["at"], row["day"], row["uci"] == move, True)
            for row in games.get(position, [])
            if row["counts"]
        ]
    for row in conn.execute(TRIES, {"user_id": user_id, "positions": list(moves)}):
        if row["move"] == moves[row["position"]]:  # tries at another choice wait for it
            events[row["position"]].append(
                Event(row["at"], row["day"], row["played"] == row["move"], False)
            )
    return {position: remember(events[position]) for position in moves}


# --- Which moves to ask, and along which lines ---


def inside(deck: list[dict], line: list[str]) -> list[dict]:
    """The cards on the way along a line, and everything after it. `deck` is one color."""
    moves = {card["position"]: card["move"] for card in deck}
    position, found = START, {START}
    for move in line:
        if move not in replies(position):
            raise HTTPException(422, "That line can't be played.")
        position = after_move(position, move)
        found.add(position)
    todo = [position]
    while todo:
        position = todo.pop()
        if position in moves:
            after = [after_move(position, moves[position])]
        else:
            after = [at for at in replies(position).values() if at in moves]
        todo += [at for at in after if at not in found]
        found.update(after)
    return [card for card in deck if card["position"] in found]


def is_due(memory: Memory, today: date) -> bool:
    """Not twice a day: only the first try counts, so a second one couldn't clear it."""
    return not memory.fresh and memory.due <= today and memory.tried != today


def choose(deck: list[dict], known: dict[str, Memory], today: date, anyway: bool) -> list[dict]:
    """The moves to ask now: due ones, the least known first, then a few new ones, the most
    met first. `anyway` goes on past the daily limit, and with moves that aren't due."""
    due, fresh, rest = [], [], []
    for card in deck:
        memory = known[card["position"]]
        if memory.fresh:
            fresh.append((-card["games"], card))
        elif is_due(memory, today):
            due.append(((memory.streak, memory.due), card))
        else:
            rest.append(((memory.tried == today, memory.due), card))
    if anyway:
        groups = [due, fresh, rest]
    else:
        learned = sum(memory.learned == today for memory in known.values())
        groups = [due, sorted(fresh, key=lambda row: row[0])[: max(0, NEW - learned)]]
    return [card for group in groups for _, card in sorted(group, key=lambda row: row[0])][:SIZE]


def runs(chosen: list[dict]) -> list[dict]:
    """The lines to play through. Each move is asked once, in the first line that has it."""
    whole = [(card, [*card["line"], card["move"]]) for card in chosen]
    asked, found = set(), []
    for card, line in whole:
        # White's 1. e4 is also the start of Black's 1... c5, but not of the same line.
        same = [(other, way) for other, way in whole if other["color"] == card["color"]]
        if any(len(way) > len(line) and way[: len(line)] == line for _, way in same):
            continue  # a longer line goes through it
        asks = [
            other["position"]
            for other, way in same
            if other["position"] not in asked and line[: len(way)] == way
        ]
        asked.update(asks)
        found.append({"color": card["color"], "name": card["name"], "moves": line, "asks": asks})
    return found


def _good(games: list[dict]) -> list[str]:
    """Moves the analyzed games say are fine here, so a good one isn't called wrong."""
    labels = defaultdict(Counter)
    for game in games:
        if game["label"]:
            labels[game["uci"]][game["label"]] += 1
    good = {uci for uci, found in labels.items() if found.most_common(1)[0][0] == "good"}
    return sorted(good | {game["best_move"] for game in games if game["best_move"]})


def _ask(card: dict, memory: Memory, games: list[dict]) -> dict:
    """`slip` is the newest game, if something else was played there."""
    last = next((game for game in reversed(games) if game["counts"]), None)
    slipped = last and last["uci"] != card["move"]
    return {
        "ply": len(card["line"]),
        "position": card["position"],
        "move": card["move"],
        "san": card["san"],
        "fresh": memory.fresh,
        "good": _good(games),
        "slip": {"id": last["game_id"], **{key: last[key] for key in ("ply", "san", "at")}}
        if slipped
        else None,
    }


def _openings(deck: list[dict]) -> list[dict]:
    """What the filter offers: each opening, by the first position that has its name."""
    rows = {}
    for card in deck:
        family = card["name"] and family_of(card["name"])
        if family:
            key = card["color"], family
            rows.setdefault(key, {"color": card["color"], "name": family, "line": card["line"]})
    return list(rows.values())


def load(conn: Connection, user_id: UUID, day: Day) -> tuple[list[dict], dict, dict]:
    """Every move to know, how well it's known, and the games that reached it."""
    saved = load_saved(conn, user_id)
    if not saved:
        return [], {}, {}
    games = load_games(conn, user_id, day, list(saved))
    met = Counter({at: len({row["game_id"] for row in rows}) for at, rows in games.items()})
    deck = [card for color in ("white", "black") for card in cards_of(Lines(saved, color, met))]
    moves = {card["position"]: card["move"] for card in deck}
    return deck, memories(conn, user_id, moves, games) if deck else {}, games


def progress(known: dict[str, Memory], chosen: list[dict], today: date) -> dict:
    """Moves drilled anywhere today count, so there can be more than the session asks for."""
    done = sum(memory.tried == today for memory in known.values())
    return {"done": min(SIZE, done), "total": min(SIZE, done + len(chosen))}


def step(conn: Connection, user_id: UUID, day: Day) -> Step:
    deck, known, _ = load(conn, user_id, day)
    chosen = choose(deck, known, day.today, anyway=False)
    left = progress(known, chosen, day.today)
    asks = chosen[: left["total"] - left["done"]]
    fresh = sum(known[card["position"]].fresh for card in asks)
    return Step("drills", **left, about={"fresh": fresh})


@router.get("/api/drills")
def drill(
    day: Annotated[Day, Depends(user_day)],
    color: Color | None = None,
    at: Annotated[str, Query(max_length=600)] = "",
    more: bool = False,
    session: bool = False,
):
    """The lines to play through now. `at` is a line like e2e4-c7c5: only its moves and what
    comes after, due or not. `session` asks no more than today's session still needs."""
    if at and color is None:
        raise HTTPException(422, "A line needs a color.")
    with connect() as conn:
        deck, known, games = load(conn, current_user_id(), day)
    mine = [card for card in deck if color is None or card["color"] == color]
    if at:
        mine = inside(mine, at.split("-"))
    chosen = choose(mine, known, day.today, anyway=more or bool(at))
    left = progress(known, chosen, day.today)
    if session:
        chosen = chosen[: left["total"] - left["done"]]
    order = [card["position"] for card in deck]
    chosen.sort(key=lambda card: order.index(card["position"]))
    asks = {
        card["position"]: _ask(card, known[card["position"]], games.get(card["position"], []))
        for card in chosen
    }
    here = [known[card["position"]] for card in mine]
    later = [memory.due for memory in here if not memory.fresh and memory.due > day.today]
    return {
        "all": len(deck),
        "total": len(mine),
        "due": sum(is_due(memory, day.today) for memory in here),
        "fresh": sum(memory.fresh for memory in here),
        "next_due": min(later, default=None),
        "openings": _openings(deck),
        "session": left,
        "runs": [{**run, "asks": [asks[at] for at in run["asks"]]} for run in runs(chosen)],
    }


class Try(BaseModel):
    """`move` is the saved one the page asked for. `played` is null for "Show move"."""

    position: str = Field(max_length=100)
    move: UciMove
    played: UciMove | None


@router.post("/api/drills/tries")
def save_try(body: Try, day: Annotated[Day, Depends(user_day)]):
    """Keeps the first try of the day, and says when the move comes back."""
    user_id = current_user_id()
    with connect() as conn, conn.transaction():
        saved = conn.execute(
            "select 1 from public.repertoire where user_id = %s and position = %s and move = %s",
            (user_id, body.position, body.move),
        ).fetchone()
        if saved is None:
            raise HTTPException(409, "You changed this move in your repertoire. Reload the page.")
        conn.execute(SAVE, (user_id, body.position, body.move, day.today, body.played))
        games = load_games(conn, user_id, day, [body.position])
        memory = memories(conn, user_id, {body.position: body.move}, games)[body.position]
    return {"right": body.played == body.move, "next_due": memory.due}
