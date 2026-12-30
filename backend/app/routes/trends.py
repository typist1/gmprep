"""Progress. The logic is in `app/features/trends.py`."""

from typing import Annotated

from fastapi import APIRouter, Depends

from ..config import current_user_id
from ..db import connect
from ..features import trends
from ..shared import Day, user_day

router = APIRouter()


@router.get("/api/trends")
def show(day: Annotated[Day, Depends(user_day)], kind: str | None = None):
    with connect() as conn:
        return trends.build(conn, current_user_id(), day, kind)
