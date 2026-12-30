"""Puzzles that go on: when a right move only works because of the next one, that is asked too.

Stockfish decides it at that moment, since pass 2 saves no second-best move for later
positions. The reasons and the numbers are in docs/features/lines.md.
"""

import chess
from fastapi import HTTPException

from ..analysis.evaluation import CLOSE_ENOUGH
from ..analysis.judging import check
from ..analysis.live import LiveEngine
from ..config import ConfigError, second_depth

MOVES = 3  # mine, in one puzzle

# Win %, from the user's side.
ONLY = 10  # any other move would be at least a mistake
LOSING = 25

SECONDS = 3  # the user is waiting

# The best two moves by position, so a try or a hint doesn't search again. Only the newest
# are kept. After a restart they're searched again.
_found: dict[tuple[str, ...], list[dict]] = {}
KEEP = 100


def lead(tops: list[dict]) -> float:
    """How far the best move is ahead. Both have `win` from the same side as each other."""
    return abs(tops[0]["win"] - tops[1]["win"]) if len(tops) > 1 else 0


def settled(now: dict) -> bool:
    """Whether looking deeper is a waste of time: there's a choice, or clearly none."""
    return now["depth"] >= 12 and not CLOSE_ENOUGH <= lead(now["lines"]) < 25


def worth_asking(board: chess.Board, tops: list[dict]) -> bool:
    """Whether the next move is a real decision with one answer. `board` has the
    opponent's reply on top."""
    if lead(tops) < ONLY or tops[0]["win"] <= LOSING:
        return False  # that includes having only one legal move
    best, reply = chess.Move.from_uci(tops[0]["move"]), board.pop()
    took = board.is_capture(reply)
    board.push(reply)
    return not (took and best.to_square == reply.to_square)  # taking back is no puzzle


def board_after(moves: list[str]) -> chess.Board:
    board = chess.Board()
    try:
        for uci in moves:
            board.push_uci(uci)
    except ValueError:
        raise HTTPException(422, "That move isn't legal.") from None
    return board


async def best_two(live: LiveEngine, moves: list[str]) -> list[dict]:
    """Like a mistake's `top_moves`, for the position after these moves of the game."""
    key = tuple(moves)
    if key not in _found:
        board = board_after(moves)
        if not any(board.legal_moves):
            raise HTTPException(422, "The game is over there.")
        result = await check(live, board, second_depth(), settled, seconds=SECONDS, count=2)
        white = board.turn == chess.WHITE
        _found[key] = [
            top | {"win": top["win"] if white else 100 - top["win"]} for top in result["lines"]
        ]
        if len(_found) > KEEP:
            del _found[next(iter(_found))]
    return _found[key]


async def goes_on(live: LiveEngine, moves: list[str], asked: int) -> bool:
    """Whether to ask for another move. `moves` end with the opponent's reply to a right
    move, and `asked` is how many the user has found."""
    board = board_after(moves)
    if asked >= MOVES or board.is_game_over():
        return False
    try:
        return worth_asking(board, await best_two(live, moves))
    except (HTTPException, ConfigError):
        return False  # a right move still counts when Stockfish can't look further
