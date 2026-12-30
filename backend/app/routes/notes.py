"""Notes. The logic is in `app/features/notes.py`."""

from fastapi import APIRouter

from ..config import current_user_id
from ..db import connect
from ..features import notes

router = APIRouter()


@router.get("/api/notes")
def show_all():
    with connect() as conn:
        return conn.execute(notes.ALL, (current_user_id(),)).fetchall()


@router.get("/api/games/{game_id}/notes")
def show_game(game_id: int):
    with connect() as conn:
        return conn.execute(
            "select ply, text, line from public.notes"
            " where user_id = %s and game_id = %s order by ply",
            (current_user_id(), game_id),
        ).fetchall()


@router.post("/api/games/{game_id}/notes/{ply}", status_code=204)
def save_note(game_id: int, ply: int, body: notes.Note):
    with connect() as conn:
        notes.save(conn, current_user_id(), game_id, ply, body)
