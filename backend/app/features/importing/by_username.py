"""Gets games from the sites into the database, one import at a time for each user."""

import logging
from collections import Counter, defaultdict
from collections.abc import Generator
from datetime import datetime, timezone
from threading import Lock
from uuid import UUID

import psycopg

from ...config import ConfigError
from ...db import connect
from ...errors import DATABASE_DOWN
from ...sites import chesscom, lichess
from ...sites.common import Filters, ImportFailed, Notice, PlayerFound, Skipped, check_username
from ...sites.parse import ParsedGame
from .accounts import get_or_create_account, mark_synced
from .saving import save_games, saved_urls

log = logging.getLogger("uvicorn.error")
GROUP = 50  # games saved at once

FETCHERS = {"chess.com": chesscom.fetch_games, "lichess": lichess.fetch_games}

# One import at a time for each user, by hand or automatic. The server is one process.
_locks: defaultdict[UUID, Lock] = defaultdict(Lock)


def import_lock(user_id: UUID) -> Lock:
    return _locks[user_id]


def run_import(
    user_id: UUID, site: str, name: str, filters: Filters, most: int | None = None
) -> Generator[dict]:
    """Saves the games it finds and yields progress. Hold `import_lock` while it runs.

    It stops after saving `most` games. `more` in the last event says if any were left.
    """
    started = datetime.now(timezone.utc)
    saved = already_had = 0
    skipped: Counter[str] = Counter()
    more = False
    waiting: list[ParsedGame] = []  # to be saved together

    def update(kind: str, **extra) -> dict:
        counts = {"saved": saved, "already_had": already_had, "skipped": dict(skipped)}
        return {"type": kind, **counts, **extra}

    try:
        username = check_username(name)
        with connect() as conn:
            known = saved_urls(conn, user_id)
            account_id = None

            def save() -> None:
                nonlocal saved, already_had
                new = save_games(conn, user_id, waiting, account_id, started)
                saved += new
                already_had += len(waiting) - new
                waiting.clear()

            try:
                for item in FETCHERS[site](username, filters):
                    match item:
                        case PlayerFound():
                            account_id = get_or_create_account(
                                conn, user_id, site, username, filters.time_classes
                            )
                        case Notice(message):
                            save()
                            yield update("notice", message=message)
                            continue
                        case Skipped(reason):
                            skipped[reason] += 1
                        case ParsedGame() if item.url in known:
                            already_had += 1
                        case ParsedGame():
                            if saved + len(waiting) == most:
                                save()
                            if saved == most:
                                more = True
                                break
                            waiting.append(item)
                            if len(waiting) == GROUP:
                                save()
                    yield update("progress")
            except (ImportFailed, GeneratorExit):
                save()  # the site stopped answering, or the page was closed
                raise
            save()
            mark_synced(conn, user_id, account_id)
        yield update("done", more=more)
    except (ImportFailed, ConfigError) as error:
        yield update("error", message=str(error))
    except psycopg.Error as error:
        log.error("Database error during import", exc_info=error)
        yield update("error", message=DATABASE_DOWN)
    except Exception as error:
        log.error("Import failed", exc_info=error)
        yield update("error", message="Something went wrong during the import.")


def import_by_hand(user_id: UUID, site: str, name: str, filters: Filters) -> Generator[dict]:
    """Waits for an import that's already running instead of refusing."""
    with import_lock(user_id):
        yield from run_import(user_id, site, name, filters)
