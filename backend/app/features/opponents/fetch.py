"""Gets a player's public games and keeps the first moves of each."""

import logging
import re
from collections import Counter
from collections.abc import Generator, Iterator
from datetime import datetime, timedelta, timezone
from uuid import UUID

import chess
import psycopg
import requests
from psycopg import Connection
from psycopg.types.json import Jsonb

from ...config import ConfigError
from ...db import connect
from ...shared import DATABASE_DOWN
from ...sites import chesscom, lichess
from ...sites.common import ImportFailed, Notice, PlayerFound, check_username
from ...sites.parse import SkipGame, side_of
from ..openings import MAX_PLY
from .check import keep_checks

log = logging.getLogger("uvicorn.error")

# Per game type, so a lot of bullet doesn't push out the rapid games. No daily ones.
MOST = 300
TYPES = ("blitz", "rapid", "bullet", "classical")
NOT_OLDER = timedelta(days=365)
SAY_EVERY = 10  # games

SAVE = """
insert into public.opponents (user_id, site, username, name, games)
values (%s, %s, %s, %s, %s)
on conflict (user_id, site, username)
  do update set name = excluded.name, games = excluded.games, fetched_at = now()
returning id
"""

OLD = """
select games from public.opponents where user_id = %s and site = %s and username = %s for update
"""


def first_moves(sans: list[str]) -> str:
    """UCI moves from the start. Reads no further, which is most of the work saved."""
    board, moves = chess.Board(), []
    try:
        for san in sans[:MAX_PLY]:
            moves.append(board.push_san(san).uci())
    except ValueError:
        raise SkipGame("unreadable moves") from None
    if not moves:
        raise SkipGame("no moves")
    return " ".join(moves)


def _sans(pgn: str) -> list[str]:
    """The moves of a Chess.com PGN, which has clocks but no variations."""
    text = re.sub(r"\{[^}]*\}", " ", pgn.rsplit("]\n", 1)[-1])
    return [word for word in text.split() if re.match(r"[a-hKQRBNO]", word)]


def _game(color: str, winner: str | None, **details) -> dict:
    outcome = "draw" if winner is None else "won" if winner == color else "lost"
    return {"color": color, "outcome": outcome, **details}


def read_chesscom(data: dict, username: str) -> tuple[str, dict]:
    """How they write their name, and what is kept of one game."""
    pgn = data.get("pgn") or ""
    start = re.search(r'\[FEN "([^"]*)"', pgn)
    if data.get("rules") != "chess" or (start and start[1] != chess.STARTING_FEN):
        raise SkipGame("variant")
    color = side_of(username, data["white"].get("username"), data["black"].get("username"))
    me, rival = data[color], data["black" if color == "white" else "white"]
    winner = next((side for side in ("white", "black") if data[side]["result"] == "win"), None)
    loser = data["black" if winner == "white" else "white"]
    return me["username"], _game(
        color,
        winner,
        url=data["url"],
        ended=chesscom.ENDINGS.get(loser["result"]),
        time_class=data["time_class"],
        played=datetime.fromtimestamp(data["end_time"], timezone.utc).isoformat(),
        rating=me.get("rating"),
        rival_rating=rival.get("rating"),
        moves=first_moves(_sans(pgn)),
    )


def read_lichess(data: dict, username: str) -> tuple[str, dict]:
    if data["variant"] != "standard" or data["status"] in lichess.UNFINISHED:
        raise SkipGame("variant or unfinished")
    players = data["players"]
    color = side_of(username, *(players[side].get("user", {}).get("id") for side in ("white", "black")))
    me, rival = players[color], players["black" if color == "white" else "white"]
    return me["user"]["name"], _game(
        color,
        data.get("winner"),
        url=f"https://lichess.org/{data['id']}",
        ended=lichess.ENDINGS.get(data["status"]),
        time_class=lichess.SPEEDS.get(data["speed"], data["speed"]),
        played=datetime.fromtimestamp(data["lastMoveAt"] / 1000, timezone.utc).isoformat(),
        rating=me.get("rating"),
        rival_rating=rival.get("rating"),
        moves=first_moves((data.get("moves") or "").split()),
    )


def _from_lichess(username: str, since: datetime) -> Iterator:
    """One type at a time, since a request can only limit the total."""
    for name in TYPES:
        yield from lichess.raw_games(
            username,
            {"perfType": lichess.PERF_TYPES[name], "max": MOST, "since": int(since.timestamp() * 1000)},
        )


SITES = {
    "chess.com": (chesscom.raw_games, read_chesscom),
    "lichess": (_from_lichess, read_lichess),
}


def _part(site: str, kind: str, played: str, counts: Counter) -> float:
    """About how much is done, from 0 to 1. The sites don't say how many games there are, but
    they come newest first, so a game's age says how far back it is."""
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(played)) / NOT_OLDER
    if site == "lichess":  # one type after the other
        return (TYPES.index(kind) + min(1, max(age, counts[kind] / MOST))) / len(TYPES)
    return min(1, max(0, age))


def fetch(site: str, username: str) -> Generator[dict, None, tuple[str, list[dict]]]:
    """Yields progress, then returns the player's name and games, newest first."""
    source, read = SITES[site]
    name, games, counts = username, [], Counter()
    try:
        for item in source(username, datetime.now(timezone.utc) - NOT_OLDER):
            match item:
                case PlayerFound():
                    yield {"type": "progress", "games": len(games), "part": 0}
                    continue
                case Notice(message):
                    yield {"type": "notice", "message": message}
                    continue
            kind = item.get("time_class") or lichess.SPEEDS.get(item["speed"], item["speed"])
            if kind not in TYPES or counts[kind] == MOST:
                continue
            try:
                name, game = read(item, username)
            except SkipGame:
                continue
            games.append(game)
            counts[kind] += 1
            if len(games) % SAY_EVERY == 0:
                part = _part(site, kind, game["played"], counts)
                yield {"type": "progress", "games": len(games), "part": part}
            if all(counts[kind] == MOST for kind in TYPES):
                break
    except (requests.RequestException, ValueError):
        raise ImportFailed("The connection dropped. Try again.") from None
    return name, sorted(games, key=lambda game: game["played"], reverse=True)


def save(conn: Connection, user_id: UUID, site: str, username: str, name: str, games: list[dict]) -> int:
    """Replaces the games from last time, but keeps what the worker found in them."""
    with conn.transaction():
        # Locked, so the worker can't save a check of the old games in between.
        old = conn.execute(OLD, (user_id, site, username)).fetchone()
        if old:
            keep_checks(old["games"], games)
        values = (user_id, site, username, name, Jsonb(games))
        return conn.execute(SAVE, values).fetchone()["id"]


def run_fetch(user_id: UUID, site: str, name: str) -> Generator[dict]:
    """Yields `progress` and `notice`, then `done` with the opponent's id, or `error`.
    Nothing is saved before the end, so after an error the games from last time are still there."""
    try:
        username = check_username(name)
        shown, games = yield from fetch(site, username)
        if not games:
            raise ImportFailed("They have no games from the last year that can be used here.")
        with connect() as conn:
            opponent = save(conn, user_id, site, username, shown, games)
        yield {"type": "done", "id": opponent}
    except (ImportFailed, ConfigError) as error:
        yield {"type": "error", "message": str(error)}
    except psycopg.Error as error:
        log.error("Database error while saving an opponent", exc_info=error)
        yield {"type": "error", "message": DATABASE_DOWN}
    except Exception as error:
        log.error("Getting an opponent's games failed", exc_info=error)
        yield {"type": "error", "message": "Something went wrong while getting their games."}
