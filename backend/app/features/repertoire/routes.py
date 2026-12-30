"""What the pages ask for."""

from collections import Counter
from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from psycopg import Connection
from pydantic import BaseModel, Field

from ...config import current_user_id
from ...db import connect
from ...shared import Color, TimeClass, UciMove
from ..openings import MAX_PLY, family_of, load_games, visits_to
from .games import gaps, left_at, slips, suggest
from .lines import (
    FIRST_FIELDS, MAX_MOVES, Lines, after_move, checked, lines_of, load, remove, san_of, save,
)
from .pgn import from_pgn, to_pgn

router = APIRouter()

GAME = f"""
select ug.color as mine, m.color, m.ply, m.san, m.uci, {FIRST_FIELDS} as position
from public.user_games ug join public.moves m on m.game_id = ug.game_id
where ug.user_id = %s and ug.game_id = %s and m.ply <= {MAX_PLY}
order by m.ply
"""


def _openings(lines: Lines) -> list[dict]:
    """The openings the lines go through, each with where it starts and how many moves."""
    rows = {}
    for position, line in lines.mine.items():
        family = (name := lines.names[position]) and family_of(name)
        if family:
            row = rows.setdefault(family, {"name": family, "line": line, "moves": 0})
            row["moves"] += 1
    return list(rows.values())


def overview(
    conn: Connection,
    user_id: UUID,
    color: str,
    time_class: str | None = None,
    since: date | None = None,
) -> dict:
    """Everything the page needs for one color. `replies` has the answered moves of each of
    the opponent's positions, which the user's games may never have reached."""
    saved = load(conn, user_id)
    games = load_games(conn, user_id, color, time_class, since)
    visits = visits_to(games)
    lines = Lines(saved, color, Counter({at: len(found) for at, found in visits.items()}))
    left = Counter()
    if lines.mine:
        left.update((left_at(game["moves"], lines) or {"by": "stayed"})["by"] for game in games)
    return {
        "moves": len(lines.mine),
        "lines": sum(not lines.answers(position) for position in lines.theirs),
        "openings": _openings(lines),
        "aside": lines.aside,
        "replies": {
            position: [
                {"uci": uci, "san": san_of(position, uci), "answer": san_of(after, lines.saved[after])}
                for uci in lines.answers(position)
                if (after := after_move(position, uci))
            ]
            for position in lines.theirs
        },
        "games": {"total": len(games), **left} if lines.mine else None,
        "gaps": gaps(lines, visits),
        "slips": slips(lines, visits),
        "suggestions": suggest(visits, lines.saved, color),
    }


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
        raise HTTPException(422, "That move can't be played there.") from None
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
    """Where one game left the lines. `left` is null if it didn't, or there are no lines."""
    with connect() as conn:
        user_id = current_user_id()
        moves = conn.execute(GAME, (user_id, game_id)).fetchall()
        if not moves:
            raise HTTPException(404, "Game not found.")
        lines = Lines(load(conn, user_id), moves[0]["mine"])
    return {"moves": len(lines.mine), "left": left_at(moves, lines) if lines.mine else None}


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
    """Adds the lines of a PGN. Never changes a move the user already chose, and leaves out
    the moves that could only follow a different choice."""
    moves, skipped = from_pgn(body.pgn, body.color)
    if not moves:
        raise HTTPException(422, "There are no lines from the start of a game in this text.")
    with connect() as conn:
        user_id = current_user_id()
        saved = load(conn, user_id)
        new = {at: move for at, move in moves.items() if at not in saved}
        reached = Lines({**new, **saved}, body.color).mine
        before = save(conn, user_id, {at: move for at, move in new.items() if at in reached})
    return {
        "before": before,
        "different": sum(saved.get(at, move) != move for at, move in moves.items()),
        "left_out": len(new) - len(before),
        "others": skipped["others"],
        "unreadable": skipped["starts"] + skipped["broken"],
    }
