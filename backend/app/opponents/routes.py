"""What the page asks for."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import current_user_id
from ..db import connect
from ..openings import load_games
from ..repertoire.lines import load
from ..routes.importing import stream
from ..shared import Color, TimeClass
from ..store import OUTCOME
from .fetch import run_fetch
from .prep import report

router = APIRouter()

ABOUT = "id, site, username, name, fetched_at"

# Only ones from the same site: another site's player with that name can be anyone.
MET = f"""
select g.id, ug.color, {OUTCOME} as outcome, g.time_class, g.date_played, g.opening_name
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %s and g.source = %s
  and lower(case ug.color when 'white' then g.black else g.white end) = %s
order by g.date_played desc nulls last, g.id desc
"""


class Player(BaseModel):
    site: Literal["chess.com", "lichess"]
    username: str


@router.get("/api/opponents")
def list_opponents():
    with connect() as conn:
        return conn.execute(
            f"select {ABOUT}, jsonb_array_length(games) as games from public.opponents"
            " where user_id = %s order by fetched_at desc, id desc",
            (current_user_id(),),
        ).fetchall()


@router.post("/api/opponents")
def fetch_opponent(body: Player):
    """Adds a player, or gets their games again."""
    return stream(run_fetch(current_user_id(), body.site, body.username))


@router.get("/api/opponents/{opponent_id}")
def prepare(
    opponent_id: int, color: Color, time_class: TimeClass | None = None, since: date | None = None
):
    with connect() as conn:
        user_id = current_user_id()
        row = conn.execute(
            f"select {ABOUT}, games from public.opponents where user_id = %s and id = %s",
            (user_id, opponent_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "That opponent isn't saved anymore.")
        games = row.pop("games")
        own, saved = load_games(conn, user_id, color), load(conn, user_id)
        met = conn.execute(MET, (user_id, row["site"], row["username"])).fetchall()
    return {
        "opponent": {**row, "games": len(games)},
        "met": met,
        **report(games, own, saved, color, time_class, since),
    }


@router.post("/api/opponents/{opponent_id}/remove", status_code=204)
def remove_opponent(opponent_id: int):
    with connect() as conn:
        conn.execute(
            "delete from public.opponents where user_id = %s and id = %s",
            (current_user_id(), opponent_id),
        )
