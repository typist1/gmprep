"""Moves other players choose. The logic is in `app/features/explorer.py`."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..config import current_user_id
from ..db import connect
from ..errors import Invalid
from ..features import explorer
from ..features.repertoire.lines import checked
from .inputs import Color, TimeClass

router = APIRouter()


def known_position(position: Annotated[str, Query(max_length=100)]) -> str:
    try:
        return checked(position, None)[0]
    except ValueError:
        raise Invalid("That isn't a position from a game.") from None


@router.get("/api/explorer")
def show(
    position: Annotated[str, Depends(known_position)],
    players: explorer.Players,
    time_class: TimeClass | None = None,
):
    return explorer.look_up(current_user_id(), position, players, time_class)


@router.get("/api/explorer/unmet")
def show_unmet(color: Color, players: explorer.Players, time_class: TimeClass | None = None):
    with connect() as conn:
        return explorer.unmet_so_far(conn, current_user_id(), color, players, time_class)
