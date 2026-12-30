"""Play it out. The logic is in `app/features/playout.py`."""

from datetime import date
from typing import Annotated

import chess
import chess.engine
from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from ..analysis.engine import score_values
from ..analysis.evaluation import label_for
from ..config import current_user_id
from ..db import connect
from ..features import playout
from ..shared import check_today

router = APIRouter()


@router.get("/api/playout")
def next_playout(today: date, skip: Annotated[list[int], Query(max_length=500)] = []):
    """The position to play next, and how many are waiting."""
    check_today(today)
    user_id = current_user_id()
    with connect() as conn:
        picked = playout.pick(conn, user_id, today, skip)
        game_id = picked.pop("game_id")
        return {**picked, "exercise": playout.load(conn, user_id, game_id) if game_id else None}


@router.get("/api/playout/{game_id}")
def one_playout(game_id: int):
    with connect() as conn:
        found = playout.load(conn, current_user_id(), game_id)
    if found is None:
        raise HTTPException(404, "There's no position to play out in this game.")
    return found


@router.post("/api/playout/{game_id}/move")
async def answer_move(game_id: int, body: playout.PlayedMove):
    """Judges the user's last move and answers it, or says how it ended and saves that."""
    board = body.board()
    mine = not board.turn
    if len(body.moves) < body.ply or mine != (body.ply % 2 == 1):
        raise HTTPException(422, "It isn't Stockfish's turn.")

    reply, best = None, None
    ended = playout.ended_by_rule(board)
    if ended:
        cp, mate = (None, 0) if ended == "checkmate" else (0, None)
        found = score_values(cp, mate, board.turn, chess.WHITE)
    else:
        found = await playout.search(board)
    win = found["win"] if mine == chess.WHITE else 100 - found["win"]

    if not ended:
        ended = playout.ended_by_eval([*body.wins, win])
    if not ended:
        line = found["lines"][0]["line"]
        reply, best = line[0], line[1] if len(line) > 1 else None
        board.push_uci(reply)
        ended = playout.ended_by_rule(board)
        if ended == "checkmate":
            ended = "checkmated"
        body.moves.append(reply)
    over = None
    if ended:
        converted = ended in playout.CONVERTED
        next_due = await run_in_threadpool(playout.save, game_id, body, ended, converted)
        over = {"ended": ended, "converted": converted, "next_due": next_due}
    return {
        "eval": {name: found[name] for name in ("cp", "mate", "win")},  # White's side
        "label": label_for(max(0.0, body.wins[-1] - win)),
        "reply": reply,
        "best": best,  # the user's best move after the reply. Only shown at the end
        "over": over,
    }


@router.post("/api/playout/{game_id}/resign")
def resign(game_id: int, body: playout.Played):
    body.board()
    next_due = playout.save(game_id, body, "resigned", False)
    return {"ended": "resigned", "converted": False, "next_due": next_due}
