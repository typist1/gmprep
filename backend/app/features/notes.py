"""What the user wrote about a move or a game. The reasons are in docs/features/notes.md.

A note can give away the answer to a puzzle, so nothing here may be sent with a question.
"""

from uuid import UUID

import chess
from fastapi import APIRouter, HTTPException
from psycopg import Connection
from pydantic import BaseModel, Field, field_validator

from ..config import current_user_id
from ..db import connect
from ..shared import UciMove

router = APIRouter()

LONGEST = 500  # characters
LONGEST_LINE = 60  # moves by either side

# Ply 0 is the whole game, which has no move.
PLACE = """
select m.fen_before
from public.user_games ug
join public.games g on g.id = ug.game_id
left join public.moves m on m.game_id = g.id and m.ply = %(ply)s
where ug.user_id = %(user_id)s and ug.game_id = %(game_id)s and (m.id is not null or %(ply)s = 0)
"""

# Saving the same thing again doesn't make it the newest.
SAVE = """
insert into public.notes as n (user_id, game_id, ply, text, line)
values (%(user_id)s, %(game_id)s, %(ply)s, %(text)s, %(line)s)
on conflict (user_id, game_id, ply) do update
set text = excluded.text, line = excluded.line, updated_at = now()
where (n.text, n.line) is distinct from (excluded.text, excluded.line)
"""

ALL = """
select n.game_id, n.ply, n.text, n.line, n.updated_at, m.san, m.fen_before,
  g.white, g.black, g.result, g.date_played, ug.color
from public.notes n
join public.user_games ug on ug.user_id = n.user_id and ug.game_id = n.game_id
join public.games g on g.id = n.game_id
left join public.moves m on m.game_id = n.game_id and m.ply = n.ply
where n.user_id = %s
order by n.updated_at desc, n.game_id desc, n.ply
"""


class Note(BaseModel):
    text: str = Field(max_length=LONGEST)
    # From the position before the move the note is on.
    line: list[UciMove] = Field([], max_length=LONGEST_LINE)

    @field_validator("text")
    @classmethod
    def clean(cls, text: str) -> str:
        return text.replace("\x00", "").strip()  # Postgres can't store that character


def can_be_played(fen: str, line: list[str]) -> bool:
    board = chess.Board(fen)
    try:
        for uci in line:
            board.push_uci(uci)
    except ValueError:
        return False
    return True


def save(conn: Connection, user_id: UUID, game_id: int, ply: int, note: Note) -> None:
    """Replaces the note there. An empty one is deleted."""
    values = {"user_id": user_id, "game_id": game_id, "ply": ply}
    place = conn.execute(PLACE, values).fetchone()
    if place is None:
        raise HTTPException(404, "There is no such move in your games.")
    if note.line and not (place["fen_before"] and can_be_played(place["fen_before"], note.line)):
        raise HTTPException(422, "That line can't be played there.")
    if note.text or note.line:
        conn.execute(SAVE, {**values, "text": note.text, "line": note.line})
    else:
        conn.execute(
            "delete from public.notes"
            " where user_id = %(user_id)s and game_id = %(game_id)s and ply = %(ply)s",
            values,
        )


@router.get("/api/notes")
def show_all():
    with connect() as conn:
        return conn.execute(ALL, (current_user_id(),)).fetchall()


@router.get("/api/games/{game_id}/notes")
def show_game(game_id: int):
    with connect() as conn:
        return conn.execute(
            "select ply, text, line from public.notes"
            " where user_id = %s and game_id = %s order by ply",
            (current_user_id(), game_id),
        ).fetchall()


@router.post("/api/games/{game_id}/notes/{ply}", status_code=204)
def save_note(game_id: int, ply: int, body: Note):
    with connect() as conn:
        save(conn, current_user_id(), game_id, ply, body)
