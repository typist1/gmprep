import json
import logging
from collections import Counter
from collections.abc import Iterator
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from . import chesscom, lichess, store
from .config import ConfigError, current_user_id
from .db import connect
from .parse import ParsedGame, SkipGame, parse_pasted, split_pgn
from .sites import Filters, ImportFailed, Notice, PlayerFound, Skipped, check_username

log = logging.getLogger("uvicorn.error")
app = FastAPI(title="gmPrep")

FETCHERS = {"chess.com": chesscom.fetch_games, "lichess": lichess.fetch_games}
DATABASE_DOWN = "Could not use the database. Check DATABASE_URL and password in backend/.env."
Color = Literal["white", "black"]
TimeClass = Literal["bullet", "blitz", "rapid", "classical", "daily"]


@app.exception_handler(ConfigError)
def config_error(_: Request, error: ConfigError):
    return JSONResponse({"detail": str(error)}, status_code=500)


@app.exception_handler(psycopg.Error)
def database_error(_: Request, error: psycopg.Error):
    log.error("Database error", exc_info=error)
    return JSONResponse({"detail": DATABASE_DOWN}, status_code=503)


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


def run_import(body: ImportRequest, user_id: UUID) -> Iterator[dict]:
    saved = already_had = 0
    skipped: Counter[str] = Counter()

    def update(kind: str, **extra) -> dict:
        counts = {"saved": saved, "already_had": already_had, "skipped": dict(skipped)}
        return {"type": kind, **counts, **extra}

    try:
        username = check_username(body.username)
        with connect() as conn:
            known = store.saved_urls(conn, user_id)
            account_id = None
            for item in FETCHERS[body.site](username, body.filters()):
                match item:
                    case PlayerFound():
                        account_id = store.get_or_create_account(
                            conn, user_id, body.site, username
                        )
                    case Notice(message):
                        yield update("notice", message=message)
                        continue
                    case Skipped(reason):
                        skipped[reason] += 1
                    case ParsedGame():
                        if item.url not in known and store.save_game(
                            conn, user_id, item, item.color, account_id
                        ):
                            saved += 1
                        else:
                            already_had += 1
                yield update("progress")
            store.mark_synced(conn, user_id, account_id)
        yield update("done")
    except (ImportFailed, ConfigError) as error:
        yield update("error", message=str(error))
    except psycopg.Error as error:
        log.error("Database error during import", exc_info=error)
        yield update("error", message=DATABASE_DOWN)
    except Exception as error:
        log.error("Import failed", exc_info=error)
        yield update("error", message="Something went wrong during the import.")


@app.post("/api/import")
def import_games(body: ImportRequest):
    user_id = current_user_id()
    lines = (json.dumps(event) + "\n" for event in run_import(body, user_id))
    return StreamingResponse(lines, media_type="application/x-ndjson")


class PgnText(BaseModel):
    pgn: str = Field(min_length=1, max_length=5_000_000)


class PgnChoice(PgnText):
    color: Color


class PgnImport(BaseModel):
    games: list[PgnChoice] = Field(min_length=1, max_length=1000)


def _known(name: str | None) -> str | None:
    return None if name in (None, "", "?") else name


@app.post("/api/pgn/preview")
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


@app.post("/api/pgn/import")
def import_pgn(body: PgnImport):
    user_id = current_user_id()
    saved = already_had = 0
    skipped: Counter[str] = Counter()
    lookups: dict = {}
    with connect() as conn:
        for choice in body.games:
            try:
                game = parse_pasted(choice.pgn)
            except SkipGame as reason:
                skipped[str(reason)] += 1
                continue
            if game.source == "chess.com":
                game.url = chesscom.resolve_uuid_link(game, lookups)
            if store.save_game(conn, user_id, game, choice.color):
                saved += 1
            else:
                already_had += 1
    return {"saved": saved, "already_had": already_had, "skipped": skipped}


@app.get("/api/games")
def games(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    with connect() as conn:
        return store.list_games(conn, current_user_id(), limit, offset)


@app.get("/api/accounts")
def accounts():
    with connect() as conn:
        return store.list_accounts(conn, current_user_id())


@app.get("/api/analysis")
def analysis():
    with connect() as conn:
        return store.analysis_progress(conn, current_user_id())
