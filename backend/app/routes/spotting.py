"""Is it safe? The logic is in `app/features/spotting.py`."""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..analysis import motifs
from ..config import current_user_id
from ..db import connect
from ..features import spotting
from ..features.puzzles import moves_before
from ..shared import UciMove

router = APIRouter()


@router.get("/api/spot")
def next_round():
    """A round without the answers. Only full ones: with fewer unsafe moves left than a round
    can have, their number would be known."""
    user_id = current_user_id()
    with connect() as conn:
        unsafe = spotting.allowed(conn, user_id)
        positions = []
        if len(unsafe) >= max(spotting.UNSAFE):
            fine = conn.execute(spotting.FINE, {"user_id": user_id}).fetchall()
            positions = spotting.pick(unsafe, fine)
    return {"positions": [{name: found[name] for name in spotting.QUESTION} for found in positions]}


@router.get("/api/spot/so-far")
def so_far():
    with connect() as conn:
        return conn.execute(spotting.SO_FAR, (current_user_id(),)).fetchone()


class Answer(BaseModel):
    reply: UciMove | None  # how the opponent punishes it, None = it's safe


@router.post("/api/spot/{move_id}")
async def answer(move_id: int, body: Answer):
    """Judges the answer, saves the first one and explains it."""
    user_id = current_user_id()

    def find():
        with connect() as conn:
            found = conn.execute(
                f"{spotting.FOUND} and m.id = %(id)s", {"user_id": user_id, "id": move_id}
            ).fetchone()
            tactic = motifs.tactics(*(found[name] for name in motifs.INPUTS)) if found else None
            # Bad moves without a tactic are never asked, since they have no clear answer.
            good = found and found["label"] == "good"
            if not found or not (found["best_reply"] if good else tactic["allowed"]):
                raise HTTPException(404, "That move isn't there anymore.")
            found["moves_before"] = moves_before(conn, found)
            return found, None if good else tactic["allowed"]

    found, tactic = await run_in_threadpool(find)
    judgement = await spotting.judge(found, body.reply) if body.reply else None
    hit = bool(judgement and spotting.punishes(found, judgement))
    unsafe = bool(tactic) or hit

    def keep():
        with connect() as conn:
            conn.execute(
                "insert into public.spot_tries (user_id, move_id, unsafe, reply, found)"
                " values (%s, %s, %s, %s, %s) on conflict do nothing",
                (user_id, move_id, unsafe, body.reply, hit),
            )

    await run_in_threadpool(keep)
    return {
        "unsafe": unsafe,
        "found": hit,
        "judgement": judgement,
        "tactic": tactic,
        "line": found["punishing_line"] if tactic else [],
        "cp": found["cp_after"],
        "mate": found["mate_after"],
        "win": found["win_after"] if found["color"] == "white" else 100 - found["win_after"],
        "game_id": found["game_id"],
        "ply": found["ply"],
    }
