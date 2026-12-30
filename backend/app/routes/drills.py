"""Opening drills. The logic is in `app/features/drills.py`."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..features import drills
from .inputs import Color, UciMove, UserDay

router = APIRouter()


@router.get("/api/drills")
def drill(
    day: UserDay,
    color: Color | None = None,
    at: Annotated[str, Query(max_length=600)] = "",
    more: bool = False,
    session: bool = False,
):
    with connect() as conn:
        return drills.page(conn, current_user_id(), day, color, at, more, session)


class Try(BaseModel):
    """`move` is the saved one the page asked for. `played` is null for "Show move"."""

    position: str = Field(max_length=100)
    move: UciMove
    played: UciMove | None


@router.post("/api/drills/tries")
def save_try(body: Try, day: UserDay):
    with connect() as conn:
        return drills.save_try(
            conn, current_user_id(), day, body.position, body.move, body.played
        )
