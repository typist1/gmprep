"""Linked accounts and importing. The logic is in `app/features/importing/`."""

from typing import Literal

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from ..config import current_user_id
from ..db import connect
from ..features.importing import accounts, by_username, pasted, syncing
from ..sites.common import Filters
from .inputs import Color, TimeClass
from .streaming import stream

router = APIRouter()


@router.get("/api/accounts")
def list_accounts():
    with connect() as conn:
        return accounts.list_accounts(conn, current_user_id())


class AutoImport(BaseModel):
    on: bool
    types: set[TimeClass] = Field(min_length=1)


@router.post("/api/accounts/{account_id}/auto", status_code=204)
def set_auto_import(account_id: int, body: AutoImport):
    with connect() as conn:
        accounts.set_auto_import(conn, current_user_id(), account_id, body.on, body.types)


@router.post("/api/sync")
def sync():
    return stream(syncing.run_sync(current_user_id()))


class ImportRequest(BaseModel):
    site: Literal["chess.com", "lichess"]
    username: str
    mode: Literal["dates", "count", "all"]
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
        if self.mode == "all":
            return Filters(self.time_classes)
        return Filters(self.time_classes, since=self.since, until=self.until)


@router.post("/api/import")
def import_games(body: ImportRequest):
    events = by_username.import_by_hand(
        current_user_id(), body.site, body.username, body.filters()
    )
    return stream(events)


class PgnText(BaseModel):
    pgn: str = Field(min_length=1, max_length=5_000_000)


class PgnChoice(PgnText):
    color: Color


class PgnImport(BaseModel):
    games: list[PgnChoice] = Field(min_length=1, max_length=1000)


@router.post("/api/pgn/preview")
def preview_pgn(body: PgnText):
    with connect() as conn:
        return {"games": pasted.preview(conn, current_user_id(), body.pgn)}


@router.post("/api/pgn/import")
def import_pgn(body: PgnImport):
    games = [(choice.pgn, choice.color) for choice in body.games]
    with connect() as conn:
        return pasted.import_pasted(conn, current_user_id(), games)
