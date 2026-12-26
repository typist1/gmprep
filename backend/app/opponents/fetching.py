"""Getting games goes on when the page is closed. One player at a time, in the order asked for.

This only lives as long as the server. Nothing is saved before all games are there, so after a
restart the games just have to be asked for again.
"""

import itertools
import threading
from collections.abc import Generator
from dataclasses import asdict, dataclass
from queue import Queue
from uuid import UUID

from .fetch import run_fetch


@dataclass
class Fetching:
    id: int
    user_id: UUID
    site: str
    username: str
    games: int = 0
    part: float = 0.0  # how far it is, from 0 to 1
    message: str | None = None  # why it takes longer
    error: str | None = None  # set once it failed


_all: dict[int, Fetching] = {}
_lock = threading.Lock()
_ids = itertools.count(1)
_queue: Queue[Fetching] = Queue()
_thread: threading.Thread | None = None


def start(user_id: UUID, site: str, username: str) -> None:
    """Does nothing if it's already on its way. Trying again replaces a failed one."""
    global _thread
    with _lock:
        for old in [one for one in _all.values()
                    if (one.user_id, one.site, one.username) == (user_id, site, username)]:
            if old.error is None:
                return
            del _all[old.id]
        fetching = Fetching(next(_ids), user_id, site, username)
        _all[fetching.id] = fetching
        _queue.put(fetching)
        if _thread is None or not _thread.is_alive():
            # A daemon, so stopping the server never waits for a rate limit.
            _thread = threading.Thread(target=_work, name="opponents", daemon=True)
            _thread.start()


def _work() -> None:
    while True:
        fetching = _queue.get()
        follow(fetching, run_fetch(fetching.user_id, fetching.site, fetching.username))
        _queue.task_done()


def follow(fetching: Fetching, events: Generator[dict]) -> None:
    for event in events:
        match event["type"]:
            case "progress":
                fetching.games = event["games"]
                fetching.part = max(fetching.part, event["part"])
                fetching.message = None
            case "notice":
                fetching.message = event["message"]
            case "error":
                fetching.error = event["message"]
            case "done":
                with _lock:
                    _all.pop(fetching.id, None)


def of(user_id: UUID) -> list[dict]:
    with _lock:
        mine = [asdict(one) for one in _all.values() if one.user_id == user_id]
    return [{name: value for name, value in one.items() if name != "user_id"} for one in mine]


def forget(user_id: UUID, id: int) -> None:
    """Takes away a failed one, once the user has seen it."""
    with _lock:
        if id in _all and _all[id].user_id == user_id and _all[id].error:
            del _all[id]
