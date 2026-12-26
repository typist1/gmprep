"""Keeps what was read from the user's games until one of those games changes. The database is
far away, so downloading takes much longer than working things out.

Every write to a game's moves or mistakes also updates its row in `games`, in the same
transaction (see jobs.py). Postgres changes a row's `xmin` with every update, so it tells
whether anything about the game is new. The versions are always read before the rows: then a
change in between is only read twice, never missed.
"""

from collections import OrderedDict, defaultdict
from collections.abc import Callable
from threading import Lock
from typing import Any
from uuid import UUID

from psycopg import Connection

Versions = dict[int, str]

VERSIONS = """
select g.id, g.xmin::text as version
from public.user_games ug join public.games g on g.id = ug.game_id where ug.user_id = %s
"""


def versions(conn: Connection, user_id: UUID) -> Versions:
    """One for each of the user's games. A different one means that the game changed."""
    return {row["id"]: row["version"] for row in conn.execute(VERSIONS, (user_id,))}


class ByGame:
    """What `make` gives for each row of a query, by the row's `id`. Only games that are new or
    changed are read again. The query takes %(user_id)s and %(games)s, and has a `game_id`.

    Everybody gets the same values, so nobody may change them.
    """

    def __init__(self, query: str, make: Callable[[dict], Any]) -> None:
        self._query, self._make = query, make
        self._lock = Lock()  # two requests at once shouldn't both download everything
        self._kept: dict[str, dict[int, tuple[str, dict[int, Any]]]] = {}

    def load(self, conn: Connection, user_id: UUID) -> dict[int, Any]:
        with self._lock:
            now = versions(conn, user_id)
            old = self._kept.get(str(user_id), {})
            same = {game for game, version in now.items() if game in old and old[game][0] == version}
            changed = [game for game in now if game not in same]
            found: dict[int, dict[int, Any]] = defaultdict(dict)
            if changed:
                for row in conn.execute(self._query, {"user_id": user_id, "games": changed}):
                    found[row["game_id"]][row["id"]] = self._make(row)
            kept = {
                game: old[game] if game in same else (version, found.get(game, {}))
                for game, version in now.items()
            }
            self._kept[str(user_id)] = kept
        return {id: value for _, values in kept.values() for id, value in values.items()}


class Newest:
    """The last few results of something that depends on all of the user's games."""

    def __init__(self, most: int = 20) -> None:
        self._most = most
        self._lock = Lock()
        self._kept: OrderedDict[tuple, tuple[Versions, Any]] = OrderedDict()

    def get(self, conn: Connection, user_id: UUID, about: tuple, work: Callable[[], Any]) -> Any:
        """`about` is everything else that the result depends on. Nobody may change the result."""
        key = (str(user_id), *about)
        with self._lock:
            now = versions(conn, user_id)
            if key not in self._kept or self._kept[key][0] != now:
                self._kept[key] = now, work()
            self._kept.move_to_end(key)
            while len(self._kept) > self._most:
                self._kept.popitem(last=False)
            return self._kept[key][1]
