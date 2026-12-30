"""Moves other players choose. The logic is in `app/features/explorer.py`."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ..config import current_user_id
from ..db import connect
from ..features import explorer
from ..features.repertoire.lines import checked, lines_of
from ..shared import Color, TimeClass

router = APIRouter()


def known_position(position: Annotated[str, Query(max_length=100)]) -> str:
    try:
        return checked(position, None)[0]
    except ValueError:
        raise HTTPException(422, "That isn't a position from a game.") from None


@router.get("/api/explorer")
def show(
    position: Annotated[str, Depends(known_position)],
    players: explorer.Players,
    time_class: TimeClass | None = None,
):
    try:
        return explorer.look_up(position, players, time_class)
    except explorer.Refused as problem:
        raise HTTPException(503, str(problem)) from None


@router.get("/api/explorer/unmet")
def show_unmet(color: Color, players: explorer.Players, time_class: TimeClass | None = None):
    """From what is kept already. The page looks up `missing` one by one and asks again."""
    with connect() as conn:
        user_id = current_user_id()
        lines = lines_of(conn, user_id, color)
        group = explorer.group_of(conn, user_id, players, time_class)
        found = explorer.kept(conn, list(lines.theirs), group)
    answers = {position: row["answer"] for position, row in found.items()}
    old = frozenset(position for position, row in found.items() if not row["fresh"])
    rows, missing = explorer.unmet(lines, answers, old)
    return {"who": group.name, "replies": rows, "missing": missing}
