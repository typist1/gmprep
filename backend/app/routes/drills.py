"""Opening drills. The logic is in `app/features/drills.py`."""

from collections import Counter, defaultdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..features import drills
from ..features.openings import family_of
from ..shared import Color, Day, UciMove, user_day

router = APIRouter()


def _good(games: list[dict]) -> list[str]:
    """Moves the analyzed games say are fine here, so a good one isn't called wrong."""
    labels = defaultdict(Counter)
    for game in games:
        if game["label"]:
            labels[game["uci"]][game["label"]] += 1
    good = {uci for uci, found in labels.items() if found.most_common(1)[0][0] == "good"}
    return sorted(good | {game["best_move"] for game in games if game["best_move"]})


def _ask(card: dict, memory: drills.Memory, games: list[dict]) -> dict:
    """`slip` is the newest game, if something else was played there."""
    last = next((game for game in reversed(games) if game["counts"]), None)
    slipped = last and last["uci"] != card["move"]
    return {
        "ply": len(card["line"]),
        "position": card["position"],
        "move": card["move"],
        "san": card["san"],
        "fresh": memory.fresh,
        "good": _good(games),
        "slip": {"id": last["game_id"], **{key: last[key] for key in ("ply", "san", "at")}}
        if slipped
        else None,
    }


def _openings(deck: list[dict]) -> list[dict]:
    """What the filter offers: each opening, by the first position that has its name."""
    rows = {}
    for card in deck:
        family = card["name"] and family_of(card["name"])
        if family:
            key = card["color"], family
            rows.setdefault(key, {"color": card["color"], "name": family, "line": card["line"]})
    return list(rows.values())


@router.get("/api/drills")
def drill(
    day: Annotated[Day, Depends(user_day)],
    color: Color | None = None,
    at: Annotated[str, Query(max_length=600)] = "",
    more: bool = False,
    session: bool = False,
):
    """The lines to play through now. `at` is a line like e2e4-c7c5: only its moves and what
    comes after, due or not. `session` asks no more than today's session still needs."""
    if at and color is None:
        raise HTTPException(422, "A line needs a color.")
    with connect() as conn:
        deck, known, games = drills.load(conn, current_user_id(), day)
    mine = [card for card in deck if color is None or card["color"] == color]
    if at:
        mine = drills.inside(mine, at.split("-"))
    chosen = drills.choose(mine, known, day.today, anyway=more or bool(at))
    left = drills.progress(known, chosen, day.today)
    if session:
        chosen = chosen[: left["total"] - left["done"]]
    order = [card["position"] for card in deck]
    chosen.sort(key=lambda card: order.index(card["position"]))
    asks = {
        card["position"]: _ask(card, known[card["position"]], games.get(card["position"], []))
        for card in chosen
    }
    here = [known[card["position"]] for card in mine]
    later = [memory.due for memory in here if not memory.fresh and memory.due > day.today]
    return {
        "all": len(deck),
        "total": len(mine),
        "due": sum(drills.is_due(memory, day.today) for memory in here),
        "fresh": sum(memory.fresh for memory in here),
        "next_due": min(later, default=None),
        "openings": _openings(deck),
        "session": left,
        "runs": [{**run, "asks": [asks[at] for at in run["asks"]]} for run in drills.runs(chosen)],
    }


class Try(BaseModel):
    """`move` is the saved one the page asked for. `played` is null for "Show move"."""

    position: str = Field(max_length=100)
    move: UciMove
    played: UciMove | None


@router.post("/api/drills/tries")
def save_try(body: Try, day: Annotated[Day, Depends(user_day)]):
    """Keeps the first try of the day, and says when the move comes back."""
    user_id = current_user_id()
    with connect() as conn, conn.transaction():
        saved = conn.execute(
            "select 1 from public.repertoire where user_id = %s and position = %s and move = %s",
            (user_id, body.position, body.move),
        ).fetchone()
        if saved is None:
            raise HTTPException(409, "You changed this move in your repertoire. Reload the page.")
        conn.execute(drills.SAVE, (user_id, body.position, body.move, day.today, body.played))
        games = drills.load_games(conn, user_id, day, [body.position])
        memory = drills.memories(conn, user_id, {body.position: body.move}, games)[body.position]
    return {"right": body.played == body.move, "next_due": memory.due}
