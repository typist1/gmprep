"""What other players play in a position, from Lichess's opening explorer.

Masters work without an account. "Players like me" needs LICHESS_TOKEN. Lichess is only asked
when the user wants to see this, one request at a time, and its answers are kept.
"""

import re
import threading
import time
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

import requests
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection
from psycopg.types.json import Jsonb

from ..config import current_user_id, lichess_token
from ..db import connect
from ..shared import Color, TimeClass
from ..sites.common import RATE_LIMIT_WAIT, USER_AGENT
from .repertoire.lines import START, Lines, after_move, checked, is_over, lines_of, replies, san_of

router = APIRouter()

API = "https://explorer.lichess.org"
KEEP_DAYS = 30  # their databases grow by a month at a time
PAUSE = 0.5  # seconds between two requests
GROUPS = [0, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500]  # each goes up to the next one
# The same player's number is usually higher on Lichess, so other ratings reach up further.
REACH = {"lichess": (-100, 100)}
OTHER_REACH = (0, 200)
SPEEDS = {"daily": "correspondence"}

MIN_GAMES = 100  # with fewer games in a position, its shares say too little
MIN_CHANCE = 0.005  # a reply is worth preparing if it comes up in 1 of 200 games

Players = Literal["masters", "similar"]

NEEDS_TOKEN = (
    "Lichess only shows players like you to people with an account. Make a free token at"
    " https://lichess.org/account/oauth/token (leave every permission off), put it in"
    " backend/.env as LICHESS_TOKEN and restart the backend."
)
BAD_TOKEN = (
    "Lichess didn't accept the LICHESS_TOKEN in backend/.env. Make a new one at"
    " https://lichess.org/account/oauth/token and restart the backend."
)

# The newest games say how strong the user is now.
RATINGS = """
select time_class, source, rating from (
  select g.time_class, g.source, g.date_played,
    case ug.color when 'white' then g.white_rating else g.black_rating end as rating
  from public.user_games ug join public.games g on g.id = ug.game_id
  where ug.user_id = %(user_id)s
    and (%(time_class)s::text is null or g.time_class = %(time_class)s)
) mine
where rating is not null and time_class is not null
order by date_played desc nulls last limit 200
"""

KEPT = f"""
select position, answer, fetched_at > now() - interval '{KEEP_DAYS} days' as fresh
from public.explorer_positions where players = %s and position = any(%s)
"""

KEEP = """
insert into public.explorer_positions (position, players, answer) values (%s, %s, %s)
on conflict (position, players) do update set answer = excluded.answer, fetched_at = now()
"""


@dataclass(frozen=True)
class Group:
    """Whose games to look at. No speeds means masters, and no ratings means everybody's."""

    speeds: tuple[str, ...] = ()
    ratings: tuple[int, ...] = ()

    @property
    def key(self) -> str:
        if not self.speeds:
            return "masters"
        return f"{','.join(self.speeds)} {','.join(map(str, self.ratings))}".strip()

    @property
    def name(self) -> str:
        if not self.speeds:
            return "Master games"
        speeds = " and ".join(self.speeds)
        if not self.ratings:
            return f"Lichess {speeds}, all ratings"
        above = [group for group in GROUPS if group > self.ratings[-1]]
        top = f"to {above[0] - 1}" if above else "and up"
        return f"Lichess {speeds}, rated {self.ratings[0]} {top}"


MASTERS = Group()


def rating_groups(rating: int, source: str) -> tuple[int, ...]:
    """The Lichess groups around a rating from this site. Always next to each other."""
    down, up = REACH.get(source, OTHER_REACH)
    low = max(group for group in GROUPS if group <= max(0, rating + down))
    high = max(group for group in GROUPS if group <= max(0, rating + up))
    return tuple(group for group in GROUPS if low <= group <= high)


def similar_to(games: list[dict]) -> Group:
    """Players like the user: the game type they play most, and about as strong in it.

    Only one type, because the same number means something else in another."""
    if not games:
        return Group(("blitz", "rapid"))
    kinds = [(game["time_class"], game["source"]) for game in games]
    kind, source = max(kinds, key=kinds.count)
    found = sorted(g["rating"] for g in games if (g["time_class"], g["source"]) == (kind, source))
    return Group((SPEEDS.get(kind, kind),), rating_groups(found[len(found) // 2], source))


def group_of(
    conn: Connection, user_id: UUID, players: str, time_class: str | None = None
) -> Group:
    if players == "masters":
        return MASTERS
    values = {"user_id": user_id, "time_class": time_class}
    games = conn.execute(RATINGS, values).fetchall()
    if not games and time_class:
        return Group((SPEEDS.get(time_class, time_class),))
    return similar_to(games)


# --- Asking Lichess ---


class Refused(Exception):
    """The message is shown to the user."""


class Lichess:
    """One request at a time for the whole app, and none for a while after it says stop."""

    def __init__(self):
        self.lock = threading.Lock()
        self.not_before = 0.0
        self.limited_until = 0.0

    def ask(self, position: str, group: Group) -> dict:
        token = lichess_token()
        if group != MASTERS and not token:
            raise Refused(NEEDS_TOKEN)
        if token and not re.fullmatch(r"\w+", token, re.ASCII):
            raise Refused(BAD_TOKEN)
        # Always in the same order, because Lichess caches answers by address.
        params = {"variant": "standard", "fen": f"{position} 0 1"}
        if group != MASTERS:
            params["speeds"] = ",".join(group.speeds)
            if group.ratings:
                params["ratings"] = ",".join(map(str, group.ratings))
            params["recentGames"] = 0
        params["topGames"] = 0
        headers = {"User-Agent": USER_AGENT}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        path = "masters" if group == MASTERS else "lichess"
        with self.lock:
            if time.monotonic() < self.limited_until:
                raise Refused("Lichess asked us to slow down. Try again in a minute.")
            time.sleep(max(0.0, self.not_before - time.monotonic()))
            try:
                response = requests.get(
                    f"{API}/{path}", params=params, headers=headers, timeout=(5, 15)
                )
            except requests.RequestException:
                raise Refused("Could not reach Lichess. Check your connection.") from None
            finally:
                self.not_before = time.monotonic() + PAUSE
            if response.status_code == 429:
                self.limited_until = time.monotonic() + RATE_LIMIT_WAIT
                raise Refused("Lichess asked us to slow down. Try again in a minute.")
        if response.status_code in (401, 403):
            raise Refused(BAD_TOKEN if token else NEEDS_TOKEN)
        if not response.ok:
            raise Refused(f"Lichess returned an error ({response.status_code}).")
        try:
            return read(position, response.json())
        except (ValueError, KeyError, TypeError):
            raise Refused("Lichess answered with something we can't read.") from None


lichess = Lichess()


def read(position: str, data: dict) -> dict:
    """What we keep of an answer: {"games", "moves": [{"uci", "san", "white", "draw", "black"}]},
    most played first. The moves can be fewer than the games, since it only names the top 12."""
    after = replies(position)
    moves = []
    for move in data["moves"]:
        uci = CASTLING.get((move["san"].rstrip("+#"), move["uci"]), move["uci"])
        if uci not in after:
            raise ValueError(f"{uci} can't be played here")
        results = {"white": move["white"], "draw": move["draws"], "black": move["black"]}
        moves.append({"uci": uci, "san": san_of(position, uci), **results})
    return {"games": data["white"] + data["draws"] + data["black"], "moves": moves}


# Some of Lichess writes castling as the king taking its own rook.
CASTLING = {
    ("O-O", "e1h1"): "e1g1", ("O-O-O", "e1a1"): "e1c1",
    ("O-O", "e8h8"): "e8g8", ("O-O-O", "e8a8"): "e8c8",
}


def kept(conn: Connection, positions: list[str], group: Group) -> dict[str, dict]:
    rows = conn.execute(KEPT, (group.key, positions))
    return {row["position"]: row for row in rows}


def look_up(position: str, players: str, time_class: str | None) -> dict:
    """No database connection stays open while Lichess is thinking."""
    with connect() as conn:
        group = group_of(conn, current_user_id(), players, time_class)
        old = kept(conn, [position], group).get(position)
    if old and old["fresh"]:
        return {"who": group.name, **old["answer"]}
    try:
        answer = lichess.ask(position, group)
    except Refused:
        if old:  # last month's numbers are better than none
            return {"who": group.name, **old["answer"]}
        raise
    with connect() as conn:
        conn.execute(KEEP, (position, group.key, Jsonb(answer)))
    return {"who": group.name, **answer}


# --- Replies to get ready for ---


def played(move: dict) -> int:
    return move["white"] + move["draw"] + move["black"]


def chances(lines: Lines, answers: dict[str, dict]) -> dict[str, float | None]:
    """How often a game gets to each of the opponent's positions in the lines, if the user
    always plays their saved moves. None if a position on the way isn't looked up yet."""
    found = {}
    for position, line in lines.theirs.items():
        # Follow the line: the user's own moves are certain, the others have a share.
        chance, at = 1.0, START
        for move in line:
            if at in lines.theirs:
                if at not in answers:
                    chance = None
                    break
                chance *= share_of(answers[at], move)
            at = after_move(at, move)
        found[position] = chance
    return found


def share_of(answer: dict, uci: str) -> float:
    if answer["games"] < MIN_GAMES:
        return 0.0
    return sum(played(m) for m in answer["moves"] if m["uci"] == uci) / answer["games"]


def unmet(
    lines: Lines, answers: dict[str, dict], old: frozenset[str] = frozenset()
) -> tuple[list[dict], list[str]]:
    """Replies without an answer that others play often and the user met once at most, the
    most likely first. Then the positions to look up to be sure: the ones that never were,
    and the `old` ones."""
    rows, missing = [], []
    for position, chance in chances(lines, answers).items():
        if chance is None or chance < MIN_CHANCE:
            continue
        if position not in answers or position in old:
            missing.append(position)
        if position not in answers:
            continue
        known = lines.answers(position)
        for move in answers[position]["moves"]:
            uci = move["uci"]
            after = after_move(position, uci)
            often = chance * share_of(answers[position], uci)
            if uci in known or often < MIN_CHANCE or lines.met[after] > 1 or is_over(after):
                continue
            rows.append({
                "line": [*lines.theirs[position], uci], "name": lines.names[position],
                "one_in": max(1, round(1 / often)), "met": lines.met[after],
            })
    return sorted(rows, key=lambda row: row["one_in"]), missing


# --- What the pages ask for ---


def known_position(position: Annotated[str, Query(max_length=100)]) -> str:
    try:
        return checked(position, None)[0]
    except ValueError:
        raise HTTPException(422, "That isn't a position from a game.") from None


@router.get("/api/explorer")
def show(
    position: Annotated[str, Depends(known_position)],
    players: Players,
    time_class: TimeClass | None = None,
):
    try:
        return look_up(position, players, time_class)
    except Refused as problem:
        raise HTTPException(503, str(problem)) from None


@router.get("/api/explorer/unmet")
def show_unmet(color: Color, players: Players, time_class: TimeClass | None = None):
    """From what is kept already. The page looks up `missing` one by one and asks again."""
    with connect() as conn:
        user_id = current_user_id()
        lines = lines_of(conn, user_id, color)
        group = group_of(conn, user_id, players, time_class)
        found = kept(conn, list(lines.theirs), group)
    answers = {position: row["answer"] for position, row in found.items()}
    old = frozenset(position for position, row in found.items() if not row["fresh"])
    rows, missing = unmet(lines, answers, old)
    return {"who": group.name, "replies": rows, "missing": missing}
