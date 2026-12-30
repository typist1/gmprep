"""Judges a move the user tried instead of one of their mistakes."""

import logging

import chess
import chess.engine
from fastapi import HTTPException

from ..config import second_depth
from .evaluation import clearly_worse, judge
from .live import LiveEngine

log = logging.getLogger("uvicorn.error")


async def check(live: LiveEngine, board: chess.Board, *how, **more) -> dict:
    """`live.check`, with an error for the page when there's no result."""
    try:
        result = await live.check(board, *how, **more)
    except chess.engine.EngineError as error:
        log.error("Could not check a move", exc_info=error)
        raise HTTPException(503, "Stockfish stopped working. Try again.") from None
    if result is None:
        raise HTTPException(409, "Stockfish was busy with something else. Try again.")
    return result


async def judge_move(
    live: LiveEngine, mistake: dict, uci_move: str, depth: int | None = None
) -> dict:
    """`mistake` has the move that was played, its `top_moves` and `moves_before`.
    `depth` is pass 2's if it's left out.

    The result says nothing about the best move unless the user found it.
    """
    white = mistake["color"] == "white"
    best = mistake["top_moves"][0]
    known = next((top for top in mistake["top_moves"] if top["move"] == uci_move), None)

    if uci_move == mistake["uci"]:
        # Always wrong, even if a second search would score it a little better.
        correct, label = False, mistake["label"]
        cp, mate, win = mistake["cp_after"], mistake["mate_after"], mistake["win_after"]
        reply = mistake["punishing_line"]
    else:
        if known:
            cp, mate, win, reply = known["cp"], known["mate"], known["win"], known["line"][1:]
        else:
            board = chess.Board()
            for uci in mistake["moves_before"]:
                board.push_uci(uci)
            try:
                board.push_uci(uci_move)
            except ValueError:
                raise HTTPException(422, "That move isn't legal.") from None
            result = await check(
                live,
                board,
                depth or second_depth(),
                lambda now: clearly_worse(
                    best["win"], now["win"] if white else 100 - now["win"], now["depth"]
                ),
            )
            cp, mate = result["cp"], result["mate"]
            win = result["win"] if white else 100 - result["win"]
            reply = result["lines"][0]["line"] if result["lines"] else []
        correct, label = judge(best["win"], win)
    return {
        "correct": correct,
        "is_best": uci_move == best["move"],
        "is_original": uci_move == mistake["uci"],
        "label": label,
        "cp": cp,
        "mate": mate,
        "win": win if white else 100 - win,  # White's side, like /api/evaluate
        "reply": reply,
    }
