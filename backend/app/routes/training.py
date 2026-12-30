"""Today's session. The logic is in `app/features/training.py`."""

from fastapi import APIRouter

from ..config import current_user_id
from ..db import connect
from ..features import training
from .inputs import UserDay

router = APIRouter()


@router.get("/api/training")
def session(day: UserDay):
    return training.session(current_user_id(), day)


@router.get("/api/training/puzzle")
def next_puzzle(day: UserDay):
    with connect() as conn:
        return training.next_puzzle(conn, current_user_id(), day)
