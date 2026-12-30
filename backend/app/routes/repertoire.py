"""Repertoire. The logic is in `app/features/repertoire/`."""

from datetime import date

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..errors import Invalid
from ..features.repertoire.games import where_left
from ..features.repertoire.lines import MAX_MOVES, checked, lines_of, load, remove, save
from ..features.repertoire.overview import overview
from ..features.repertoire.pgn import add_pgn, to_pgn
from .inputs import Color, TimeClass, UciMove

router = APIRouter()


@router.get("/api/repertoire")
def show(color: Color, time_class: TimeClass | None = None, since: date | None = None):
    with connect() as conn:
        return overview(conn, current_user_id(), color, time_class, since)


@router.get("/api/repertoire/moves")
def show_moves() -> dict[str, str]:
    with connect() as conn:
        return load(conn, current_user_id())


class Choice(BaseModel):
    """The move for a position. Null takes it out."""

    position: str = Field(max_length=100)
    move: UciMove | None


class Choices(BaseModel):
    moves: list[Choice] = Field(max_length=MAX_MOVES)


@router.post("/api/repertoire/moves")
def save_moves(body: Choices):
    try:
        moves = dict(checked(choice.position, choice.move) for choice in body.moves)
    except ValueError:
        raise Invalid("That move can't be played there.") from None
    with connect() as conn:
        return {"before": save(conn, current_user_id(), moves)}


class Place(BaseModel):
    position: str = Field(max_length=100)


@router.post("/api/repertoire/remove")
def remove_move(body: Place):
    with connect() as conn:
        return {"before": remove(conn, current_user_id(), body.position)}


@router.get("/api/repertoire/games/{game_id}")
def show_game(game_id: int):
    with connect() as conn:
        return where_left(conn, current_user_id(), game_id)


@router.get("/api/repertoire/pgn")
def export_pgn(color: Color):
    with connect() as conn:
        user_id = current_user_id()
        text = to_pgn(lines_of(conn, user_id, color))
    name = f"repertoire-{color}.pgn"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return PlainTextResponse(text, media_type="application/x-chess-pgn", headers=headers)


class Pgn(BaseModel):
    color: Color
    pgn: str = Field(max_length=1_000_000)


@router.post("/api/repertoire/pgn")
def import_pgn(body: Pgn):
    with connect() as conn:
        return add_pgn(conn, current_user_id(), body.pgn, body.color)
