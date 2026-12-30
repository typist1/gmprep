"""Today's session. The logic is in `app/features/training.py`."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

from fastapi import APIRouter, Depends

from ..config import current_user_id
from ..db import MOST_IDLE, connect
from ..features import puzzles, training
from ..shared import Day, user_day

router = APIRouter()

# The steps mostly wait for the database, so they do it side by side. No more than db.py
# keeps open, or some would have to connect again every time.
_side_by_side = ThreadPoolExecutor(MOST_IDLE, thread_name_prefix="training")


@router.get("/api/training")
def session(day: Annotated[Day, Depends(user_day)]):
    user_id = current_user_id()

    def ask(what: Callable):
        with connect() as conn:
            return what(conn, user_id, day)

    *steps, days = _side_by_side.map(ask, [*training.STEPS, training.practiced_days])
    return {"steps": training.fit(steps), "streak": training.streak(days, day.today)}


@router.get("/api/training/puzzle")
def session_puzzle(day: Annotated[Day, Depends(user_day)]):
    """Like /api/puzzles/next, but in the session's order. It ends when the step is done."""
    user_id = current_user_id()
    with connect() as conn:
        found = training.todays_puzzles(conn, user_id, day)
        step = training.progress(found)
        puzzle = None
        if step["done"] < step["total"]:
            puzzle = puzzles.question(puzzles.load(conn, user_id, found["id"]))
    counts = {name: found[name] for name in ("total", "due", "fresh", "next_due")}
    return {**counts, "puzzle": puzzle, "session": step}
