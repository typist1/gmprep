"""Opponent prep. The logic is in `app/features/opponents/`."""

from datetime import date
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from ..config import current_user_id
from ..db import connect
from ..errors import Invalid
from ..features.opponents import fetching, players, saved
from ..sites.common import ImportFailed, check_username
from .inputs import Color, TimeClass

router = APIRouter()


class Player(BaseModel):
    site: Literal["chess.com", "lichess"]
    username: str


def checked_name(name: str) -> str:
    try:
        return check_username(name)
    except ImportFailed as error:
        raise Invalid(str(error)) from None


@router.get("/api/opponents")
def list_opponents():
    """`fetching` are the ones whose games are on their way."""
    # Read first: one that is done in between then shows twice for a moment, instead of never.
    on_their_way = fetching.of(current_user_id())
    with connect() as conn:
        return {"opponents": saved.everyone(conn, current_user_id()), "fetching": on_their_way}


@router.get("/api/players")
def find_players(username: str):
    """Who has this username on each site."""
    return players.look_up(checked_name(username))


@router.post("/api/opponents", status_code=202)
def fetch_opponent(body: Player):
    """Starts getting a player's games, for the first time or again."""
    fetching.start(current_user_id(), body.site, checked_name(body.username))


@router.post("/api/opponents/fetching/{fetching_id}/forget", status_code=204)
def forget_fetching(fetching_id: int):
    fetching.forget(current_user_id(), fetching_id)


@router.get("/api/opponents/{opponent_id}")
def prepare(
    opponent_id: int, color: Color, time_class: TimeClass | None = None, since: date | None = None
):
    with connect() as conn:
        found = saved.load(conn, current_user_id(), opponent_id, color)
    return saved.prepare(found, color, time_class, since)


@router.post("/api/opponents/{opponent_id}/remove", status_code=204)
def remove_opponent(opponent_id: int):
    with connect() as conn:
        saved.remove(conn, current_user_id(), opponent_id)
