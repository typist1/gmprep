"""Notes. The logic is in `app/features/notes.py`."""

from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator

from ..config import current_user_id
from ..db import connect
from ..features import notes
from .inputs import UciMove

router = APIRouter()


@router.get("/api/notes")
def all_notes():
    with connect() as conn:
        return notes.all_notes(conn, current_user_id())


@router.get("/api/games/{game_id}/notes")
def notes_of_game(game_id: int):
    with connect() as conn:
        return notes.of_game(conn, current_user_id(), game_id)


class Note(BaseModel):
    text: str = Field(max_length=notes.LONGEST)
    # From the position before the move the note is on.
    line: list[UciMove] = Field([], max_length=notes.LONGEST_LINE)

    @field_validator("text")
    @classmethod
    def clean(cls, text: str) -> str:
        return text.replace("\x00", "").strip()  # Postgres can't store that character


@router.post("/api/games/{game_id}/notes/{ply}", status_code=204)
def save_note(game_id: int, ply: int, body: Note):
    with connect() as conn:
        notes.save(conn, current_user_id(), game_id, ply, body.text, body.line)
