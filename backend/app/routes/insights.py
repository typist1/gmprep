"""Insights. The logic is in `app/features/insights.py`."""

from datetime import date
from typing import Literal

from fastapi import APIRouter

from ..config import current_user_id
from ..db import connect
from ..features import insights

router = APIRouter()


@router.get("/api/insights")
def show(
    today: date,
    time_class: Literal["all", "bullet", "blitz", "rapid", "classical", "daily"] | None = None,
    color: Literal["white", "black"] | None = None,
    since: date | None = None,
):
    with connect() as conn:
        return insights.build(conn, current_user_id(), today, time_class, color, since)
