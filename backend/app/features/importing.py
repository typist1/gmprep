"""Getting games from the sites into the database, one import at a time for each user."""

import json
import logging
from collections import Counter, defaultdict
from collections.abc import Generator
from datetime import datetime, timezone
from threading import Lock
from uuid import UUID

import psycopg
from fastapi.concurrency import iterate_in_threadpool
from fastapi.responses import StreamingResponse

from .. import store
from ..config import ConfigError
from ..db import connect
from ..shared import DATABASE_DOWN
from ..sites import chesscom, lichess
from ..sites.common import Filters, ImportFailed, Notice, PlayerFound, Skipped, check_username
from ..sites.parse import ParsedGame

log = logging.getLogger("uvicorn.error")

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

    def update(kind: str, **extra) -> dict:
        counts = {"saved": saved, "already_had": already_had, "skipped": dict(skipped)}
        return {"type": kind, **counts, **extra}

    try:
        username = check_username(name)
        with connect() as conn:
            known = store.saved_urls(conn, user_id)
            account_id = None
            for item in FETCHERS[site](username, filters):
                match item:
                    case PlayerFound():
                        account_id = store.get_or_create_account(
                            conn, user_id, site, username, filters.time_classes
                        )
                    case Notice(message):
                        yield update("notice", message=message)
                        continue
                    case Skipped(reason):
                        skipped[reason] += 1
                    case ParsedGame():
                        if item.url not in known and saved == most:
                            more = True
                            break
                        if item.url not in known and store.save_game(
                            conn, user_id, item, item.color, account_id, started
                        ):
                            saved += 1
                        else:
                            already_had += 1
                yield update("progress")
            store.mark_synced(conn, user_id, account_id)
        yield update("done", more=more)
    except (ImportFailed, ConfigError) as error:
        yield update("error", message=str(error))
    except psycopg.Error as error:
        log.error("Database error during import", exc_info=error)
        yield update("error", message=DATABASE_DOWN)
    except Exception as error:
        log.error("Import failed", exc_info=error)
        yield update("error", message="Something went wrong during the import.")


def stream(events: Generator[dict]) -> StreamingResponse:
    """One line of JSON for each event."""

    async def lines():
        try:
            async for event in iterate_in_threadpool(events):
                yield json.dumps(event) + "\n"
        finally:
            events.close()  # frees the lock right away when the page is closed halfway

    return StreamingResponse(lines(), media_type="application/x-ndjson")
