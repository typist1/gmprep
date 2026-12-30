"""Importing games, by username or from a pasted PGN."""

from collections import Counter
from collections.abc import Generator
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from .. import store
from ..config import current_user_id
from ..db import connect
from ..features import importing
from ..shared import Color, TimeClass
from ..sites import chesscom
from ..sites.common import Filters
from ..sites.parse import SkipGame, parse_pasted, split_pgn

router = APIRouter()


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


def import_by_hand(body: ImportRequest, user_id: UUID) -> Generator[dict]:
    """Waits for an import that's already running instead of refusing."""
    with importing.import_lock(user_id):
        yield from importing.run_import(user_id, body.site, body.username, body.filters())


@router.post("/api/import")
def import_games(body: ImportRequest):
    return importing.stream(import_by_hand(body, current_user_id()))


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
