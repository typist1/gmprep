"""What the Chess.com and Lichess importers share."""

import re
import time
from collections.abc import Generator
from dataclasses import dataclass
from datetime import datetime

import requests

USER_AGENT = "chess-game-importer/0.1"
RATE_LIMIT_WAIT = 60


class ImportFailed(Exception):
    """The message is shown to the user."""


@dataclass
class PlayerFound:
    """The site confirmed that the username exists."""


@dataclass
class Skipped:
    reason: str


@dataclass
class Notice:
    message: str


@dataclass
class Filters:
    time_classes: set[str]
    since: datetime | None = None
    until: datetime | None = None
    count: int | None = None


def check_username(username: str) -> str:
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]{2,30}", username):
        raise ImportFailed("That doesn't look like a valid username.")
    return username


def request(site: str, url: str, **options) -> Generator[Notice, None, requests.Response]:
    """GET that waits and retries once when rate limited. Use with `yield from`."""
    headers = {"User-Agent": USER_AGENT, **options.pop("headers", {})}
    for attempt in range(2):
        try:
            response = requests.get(url, headers=headers, timeout=(10, 60), **options)
        except requests.RequestException:
            raise ImportFailed(f"Could not reach {site}. Check your connection.") from None
        if response.status_code != 429:
            break
        response.close()
        if attempt == 0:
            yield Notice(f"{site} asked us to slow down. Waiting a minute, then trying again.")
            time.sleep(RATE_LIMIT_WAIT)
    if response.status_code == 429:
        raise ImportFailed(f"{site} is still limiting requests. Try again in a few minutes.")
    if response.status_code in (404, 410):
        response.close()
        raise ImportFailed(f"No player with that name on {site}.")
    if not response.ok:
        response.close()
        raise ImportFailed(f"{site} returned an error ({response.status_code}).")
    return response
