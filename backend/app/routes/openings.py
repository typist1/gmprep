"""Openings. The logic is in `app/features/openings.py`."""

from datetime import date

from fastapi import APIRouter

from ..config import current_user_id
from ..db import connect
from ..features import openings
from ..shared import Color, TimeClass

router = APIRouter()


@router.get("/api/openings")
def show(
    color: Color,
    time_class: TimeClass | None = None,
    since: date | None = None,
    today: date | None = None,
):
    with connect() as conn:
        return openings.explore(conn, current_user_id(), color, time_class, since, today)
