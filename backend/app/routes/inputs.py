"""What the pages can send to several routes, and the checks on it."""

from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import Depends, Query
from pydantic import Field

from ..errors import Invalid
from ..shared import Day

Color = Literal["white", "black"]
TimeClass = Literal["bullet", "blitz", "rapid", "classical", "daily"]
UciMove = Annotated[str, Field(pattern="^[a-h][1-8][a-h][1-8][qrbn]?$")]


def check_today(today: date) -> date:
    """The user's date can only be a day away from UTC. Anything else would break
    their schedule."""
    if abs(today - datetime.now(timezone.utc).date()) > timedelta(days=1):
        raise Invalid("Your computer's date looks wrong. Fix it and try again.")
    return today


def user_day(today: date, zone: str = Query(max_length=64)) -> Day:
    try:
        ZoneInfo(zone)
    except (KeyError, ValueError, OSError):
        raise Invalid("Your computer's timezone isn't known.") from None
    return Day(check_today(today), zone)


# What a route asks for: `day: UserDay`.
UserDay = Annotated[Day, Depends(user_day)]
