"""Progress. The logic is in `app/features/progress.py`."""

from fastapi import APIRouter

from ..config import current_user_id
from ..db import connect
from ..features import progress
from .inputs import UserDay

router = APIRouter()


@router.get("/api/progress")
def show(day: UserDay, kind: str | None = None):
    with connect() as conn:
        return progress.build(conn, current_user_id(), day, kind)
