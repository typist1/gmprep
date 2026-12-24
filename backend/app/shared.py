"""What several routes need: the one live Stockfish, request types and date checks."""

from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import Field

from .live import LiveEngine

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
