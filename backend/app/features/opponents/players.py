"""Looks up who has a username, so the right player gets picked."""

import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests

from ...sites import chesscom, common

LICHESS = "https://lichess.org/api"
FLAIRS = "https://lichess1.org/assets/flair/img/"
AVATARS = "https://images.chesscomfiles.com/"
WAIT = (4, 6)  # someone is typing, so this gives up early
KEEP_SECONDS = 600
MOST_KEPT = 500
SIMILAR = 4  # other Lichess names that start the same
TYPES = ("bullet", "blitz", "rapid")

_kept: dict[tuple[str, str], tuple[float, list[dict]]] = {}
_lichess_one_at_a_time = threading.Lock()


class LookupFailed(Exception):
    """The message is shown to the user."""


def _ask(site: str, method: str, url: str, **options):
    """The answer, or None if there's nobody with that name. Never waits for a rate limit."""
    headers = {"User-Agent": common.USER_AGENT}
    try:
        response = requests.request(method, url, headers=headers, timeout=WAIT, **options)
        if response.status_code in (404, 410):
            return None
        if response.status_code == 429:
            raise LookupFailed(f"{site} asked us to slow down. Try again in a minute.")
        if response.ok:
            return response.json()
    except (requests.RequestException, ValueError):
        pass
    raise LookupFailed(f"Could not reach {site}.")


def _day(seconds: float | None) -> str | None:
    return seconds and datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def from_chesscom(username: str) -> list[dict]:
    """Only the exact name: Chess.com has no public search."""
    # The same lock as for games, because it limits requests that run side by side.
    if not chesscom.ONE_AT_A_TIME.acquire(timeout=WAIT[1]):
        raise LookupFailed("Chess.com is busy with another request. Try again.")
    try:
        player = _ask("Chess.com", "GET", f"{chesscom.API}/{username}")
        if player is None:
            return []
        stats = _ask("Chess.com", "GET", f"{chesscom.API}/{username}/stats") or {}
    finally:
        chesscom.ONE_AT_A_TIME.release()
    avatar = player.get("avatar") or ""
    ratings = {name: stats.get(f"chess_{name}", {}).get("last", {}).get("rating") for name in TYPES}
    return [
        {
            "site": "chess.com",
            "username": username,
            # Their address has the name the way they write it.
            "name": player.get("url", "").rsplit("/", 1)[-1] or username,
            "real_name": player.get("name"),
            "title": player.get("title"),
            "picture": avatar if avatar.startswith(AVATARS) else None,
            "ratings": {name: rating for name, rating in ratings.items() if rating},
            "last_seen": _day(player.get("last_online")),
            "closed": player.get("status", "").startswith("closed"),
        }
    ]


def _lichess_player(user: dict) -> dict:
    flair = user.get("flair") or ""
    perfs = user.get("perfs", {})
    return {
        "site": "lichess",
        "username": user["id"],
        "name": user["username"],
        "real_name": user.get("profile", {}).get("realName"),
        "title": user.get("title"),
        # Lichess has no profile pictures, only a small icon that some people choose.
        "picture": f"{FLAIRS}{flair}.webp" if re.fullmatch(r"[a-z0-9.-]+", flair) else None,
        "ratings": {
            name: perfs[name]["rating"] for name in TYPES if perfs.get(name, {}).get("games")
        },
        "last_seen": _day(user.get("seenAt") and user["seenAt"] / 1000),
        "closed": bool(user.get("disabled")),
    }


def from_lichess(username: str) -> list[dict]:
    """The exact name first, then others that start with it."""
    with _lichess_one_at_a_time:
        names = [username]
        if len(username) >= 3:  # what Lichess asks for
            found = _ask("Lichess", "GET", f"{LICHESS}/player/autocomplete", params={"term": username})
            names += [name for name in found or [] if name != username][:SIMILAR]
        users = _ask("Lichess", "POST", f"{LICHESS}/users", data=",".join(names)) or []
    by_name = {user["id"]: user for user in users}
    # A closed account has no games to get.
    return [
        _lichess_player(by_name[name])
        for name in names
        if name in by_name and not by_name[name].get("disabled")
    ]


SITES: dict[str, Callable[[str], list[dict]]] = {
    "chess.com": from_chesscom,
    "lichess": from_lichess,
}


def _look_up(site: str, username: str) -> dict:
    since, players = _kept.get((site, username), (0, None))
    if players is None or time.time() - since > KEEP_SECONDS:
        try:
            players = SITES[site](username)
        except LookupFailed as error:
            return {"site": site, "players": [], "error": str(error)}
        if len(_kept) >= MOST_KEPT:
            _kept.clear()
        _kept[site, username] = time.time(), players
    return {"site": site, "players": players, "error": None}


def look_up(username: str) -> list[dict]:
    """Both sites at the same time, one request at a time to each."""
    with ThreadPoolExecutor(len(SITES)) as pool:
        return list(pool.map(lambda site: _look_up(site, username), SITES))
