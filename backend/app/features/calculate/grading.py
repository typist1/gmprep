"""Checks a line the user worked out in their head, move by move."""

import chess

from ...analysis.evaluation import CLOSE_ENOUGH
from ...analysis.judging import check
from ...config import second_depth
from ...errors import Invalid
from ...shared import live
from ..puzzles.lines import worth_asking

SECONDS = 3  # for one position. The user is waiting for all of them
BREAKS = 10  # win % a later move has to give away. A mistake by our own labels

# How the user can sum up the end of their line, by their win %. Like standing() in words.ts.
VERDICTS = {
    "winning": (75, 100), "better": (58, 75), "even": (42, 58), "worse": (25, 42), "losing": (0, 25),
}
NEAR = 5  # this close to the next one, both are right


def verdict_for(win: float) -> str:
    return next(name for name, (low, _) in VERDICTS.items() if win >= low)


def agrees(verdict: str, win: float) -> bool:
    low, high = VERDICTS[verdict]
    return low - NEAR <= win <= high + NEAR


def missed(top_moves: list[dict], considered: list[str]) -> list[dict]:
    """The right moves that weren't even considered."""
    best = top_moves[0]["win"]
    return [
        top for top in top_moves
        if best - top["win"] <= CLOSE_ENOUGH and top["move"] not in considered
    ]


def play(board: chess.Board, moves: list[str]) -> None:
    try:
        for uci in moves:
            board.push_uci(uci)
    except ValueError:
        raise Invalid("Your line has a move that isn't legal.") from None


async def _look(board: chess.Board, mover: chess.Color, count: int) -> dict:
    """The eval of a position, with the user's win % as `mine`."""
    result = await check(live, board, second_depth(), seconds=SECONDS, count=count)
    return {**result, "mine": result["win"] if mover == chess.WHITE else 100 - result["win"]}


async def grade(before: list[str], top_moves: list[dict], line: list[str]) -> dict:
    """`before` has the moves of the game up to the position.

    Stops at the first move that breaks the line. What comes after it, and the verdict on
    how it ends, then no longer mean anything.
    """
    board = chess.Board()
    play(board, before)
    play(board.copy(), line)
    mover = board.turn
    best = top_moves[0]
    known = next((top for top in top_moves if top["move"] == line[0]), None)
    mine, expected = best["win"], best["line"]
    found, broke, now = True, None, None
    for index, uci in enumerate(line):
        mine_to_move = board.turn == mover
        better = expected
        board.push_uci(uci)
        # Two moves only at the end, to see whether there was still a decision to make.
        now = await _look(board, mover, 2 if index == len(line) - 1 else 1)
        after = known["win"] if index == 0 and known else now["mine"]
        reply = now["lines"][0]["line"] if now["lines"] else []
        lost = mine - after if mine_to_move else after - mine
        # The first move is judged like a puzzle. Later ones have to be clearly wrong.
        if (lost > CLOSE_ENOUGH) if index == 0 else (lost >= BREAKS):
            found = index > 0
            broke = {"index": index, "mine": mine_to_move, "better": better, "reply": reply}
            break
        # The fresh eval, so the next move is compared with one from the same kind of search.
        mine, expected = now["mine"], reply
    end = {name: now[name] for name in ("cp", "mate", "win")}
    unfinished = None
    if broke is None and now["lines"]:
        # From the side to move, like worth_asking wants it.
        white = board.turn == chess.WHITE
        tops = [top | {"win": top["win"] if white else 100 - top["win"]} for top in now["lines"]]
        if worth_asking(board, tops):
            unfinished = tops[0]["line"]
    return {
        "found": found,
        "held": broke is None,
        "broke": broke,
        "end": end,
        "ends": verdict_for(now["mine"]) if broke is None else None,
        "end_win": now["mine"],
        "unfinished": unfinished,
    }


async def mark(found: dict, candidates: list[str], line: list[str], verdict: str) -> dict:
    """Everything there is to say about what the user wrote down for a position."""
    result = await grade(found["moves_before"], found["top_moves"], line)
    win = result.pop("end_win")
    return {
        **result,
        "agrees": result["held"] and agrees(verdict, win),
        "missed": missed(found["top_moves"], [*candidates, line[0]]),
    }
