"""What several routes need: the one live Stockfish, request types and date checks."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Query
from pydantic import Field

from .analysis.live import LiveEngine

# One engine for the whole app. A newer request stops the older one.
live = LiveEngine()

DATABASE_DOWN = "Could not use the database. Check DATABASE_URL and password in backend/.env."
Color = Literal["white", "black"]
TimeClass = Literal["bullet", "blitz", "rapid", "classical", "daily"]
UciMove = Annotated[str, Field(pattern="^[a-h][1-8][a-h][1-8][qrbn]?$")]


def check_today(today: date) -> date:
    """The user's date can only be a day away from UTC. Anything else would break
    their schedule."""
    if abs(today - datetime.now(timezone.utc).date()) > timedelta(days=1):
        raise HTTPException(422, "Your computer's date looks wrong. Fix it and try again.")
    return today


@dataclass(frozen=True)
class Day:
    """The user's calendar day, and the timezone that says which moments are in it."""

    today: date
    zone: str


def user_day(today: date, zone: str = Query(max_length=64)) -> Day:
    """For routes: `day: Annotated[Day, Depends(user_day)]`."""
    try:
        ZoneInfo(zone)
    except (KeyError, ValueError, OSError):
        raise HTTPException(422, "Your computer's timezone isn't known.") from None
    return Day(check_today(today), zone)


@dataclass(frozen=True)
class Step:
    """One part of today's session. See docs/features/README.md for adding one."""

    key: str
    done: int
    total: int  # 0 = nothing to do today, so it isn't shown
    about: dict = field(default_factory=dict)  # whatever its words on the page need
