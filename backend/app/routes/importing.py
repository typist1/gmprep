"""Importing games, by username or from a pasted PGN."""

import json
import logging
from collections import Counter, defaultdict
from collections.abc import Generator
from datetime import datetime, timezone
from threading import Lock
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from fastapi.concurrency import iterate_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from .. import store
from ..config import ConfigError, current_user_id
from ..db import connect
from ..shared import DATABASE_DOWN, Color, TimeClass
from ..sites import chesscom, lichess
from ..sites.common import Filters, ImportFailed, Notice, PlayerFound, Skipped, check_username
from ..sites.parse import ParsedGame, SkipGame, parse_pasted, split_pgn

log = logging.getLogger("uvicorn.error")
router = APIRouter()

FETCHERS = {"chess.com": chesscom.fetch_games, "lichess": lichess.fetch_games}


class ImportRequest(BaseModel):
    site: Literal["chess.com", "lichess"]
    username: str
    mode: Literal["dates", "count"]
    since: AwareDatetime | None = None
    until: AwareDatetime | None = None
    count: int | None = Field(None, ge=1, le=5000)
    time_classes: set[TimeClass] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self):
        if self.mode == "count" and self.count is None:
            raise ValueError("Choose how many games to import.")
        if self.mode == "dates":
            if self.since is None or self.until is None:
                raise ValueError("Choose a start and end date.")
            if self.since >= self.until:
                raise ValueError("The start date must be before the end date.")
        if self.site == "chess.com" and self.time_classes == {"classical"}:
            raise ValueError("Chess.com has no classical games.")
        return self

    def filters(self) -> Filters:
        if self.mode == "count":
            return Filters(self.time_classes, count=self.count)
        return Filters(self.time_classes, since=self.since, until=self.until)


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


def import_by_hand(body: ImportRequest, user_id: UUID) -> Generator[dict]:
    """Waits for an import that's already running instead of refusing."""
    with import_lock(user_id):
        yield from run_import(user_id, body.site, body.username, body.filters())


def stream(events: Generator[dict]) -> StreamingResponse:
    """One line of JSON for each event."""

    async def lines():
        try:
            async for event in iterate_in_threadpool(events):
                yield json.dumps(event) + "\n"
        finally:
            events.close()  # frees the lock right away when the page is closed halfway

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@router.post("/api/import")
def import_games(body: ImportRequest):
    return stream(import_by_hand(body, current_user_id()))


class PgnText(BaseModel):
    pgn: str = Field(min_length=1, max_length=5_000_000)


class PgnChoice(PgnText):
    color: Color


class PgnImport(BaseModel):
    games: list[PgnChoice] = Field(min_length=1, max_length=1000)


def _known(name: str | None) -> str | None:
    return None if name in (None, "", "?") else name


@router.post("/api/pgn/preview")
def preview_pgn(body: PgnText):
    with connect() as conn:
        accounts = store.list_accounts(conn, current_user_id())
    mine = {(account["site"], account["username"]) for account in accounts}
    games = []
    for pasted in split_pgn(body.pgn):
        game = pasted.game
        suggested = None
        if game:
            sides = [
                color
                for color in ("white", "black")
                if (game.source, (getattr(game, color) or "").lower()) in mine
            ]
            suggested = sides[0] if len(sides) == 1 else None
        games.append(
            {
                "pgn": pasted.pgn,
                "white": game.white if game else _known(pasted.headers.get("White")),
                "black": game.black if game else _known(pasted.headers.get("Black")),
                "date_played": game.date_played if game else None,
                "result": game.result if game else None,
                "ply_count": game.ply_count if game else None,
                "error": pasted.error,
                "suggested_color": suggested,
            }
        )
    return {"games": games}


@router.post("/api/pgn/import")
def import_pgn(body: PgnImport):
    user_id = current_user_id()
    saved = already_had = 0
    skipped: Counter[str] = Counter()
    lookups: dict = {}
    started = datetime.now(timezone.utc)
    with connect() as conn:
        for choice in body.games:
            try:
                game = parse_pasted(choice.pgn)
            except SkipGame as reason:
                skipped[str(reason)] += 1
                continue
            if game.source == "chess.com":
                game.url = chesscom.resolve_uuid_link(game, lookups)
            if store.save_game(conn, user_id, game, choice.color, imported_at=started):
                saved += 1
            else:
                already_had += 1
    return {"saved": saved, "already_had": already_had, "skipped": skipped}
