"""Playing an endgame out: the tablebase judges every move, and the other side answers.

The page sends every move each time, and nothing is kept between moves.
"""

import asyncio
import logging

import chess
import chess.engine

from ...analysis.judging import board_after
from ...config import ConfigError
from ...errors import Invalid, Unavailable
from ...shared import live
from ..playout import ended_by_rule
from .exercises import Exercise
from .tablebase import OTHER_SIDE, WORTH, keeping, look_up

log = logging.getLogger("uvicorn.error")
MOVE_SECONDS = 0.5
CHOICES = 4  # of Stockfish's favorite moves

# After this many of the user's moves it's enough. A win takes longer to finish.
ENOUGH = {"win": 40, "draw": 15}


def board_from(exercise: Exercise, moves: list[str]) -> chess.Board:
    return board_after(moves, f"{exercise.position} 0 1")


def ask(position: str) -> dict:
    answer = look_up(position)
    if answer["result"] is None:
        raise Unavailable("Lichess's tablebase doesn't know this position.")
    return answer


def is_finished(board: chess.Board, winner: chess.Color) -> bool:
    """Only the king is left against a queen or rook, and every player knows how to win that."""
    heavy = board.pieces(chess.QUEEN, winner) | board.pieces(chess.ROOK, winner)
    return bool(heavy) and board.occupied_co[not winner].bit_count() == 1


async def choose_reply(board: chess.Board, answer: dict) -> str:
    """The move that makes it hardest: the longest way to mate when it's lost, and otherwise
    what Stockfish likes best among the moves that don't lose."""
    moves = keeping(answer)
    if answer["result"] == "loss":
        if all(move["mate"] is not None for move in moves):
            return max(moves, key=lambda move: move["mate"])["uci"]
        return moves[0]["uci"]
    allowed = [move["uci"] for move in moves]
    try:
        found = await live.check(board, depth=30, seconds=MOVE_SECONDS, count=CHOICES)
    except (chess.engine.EngineError, OSError, ConfigError) as error:
        log.warning("Stockfish couldn't choose a move", exc_info=error)
        found = None
    liked = [line["move"] for line in found["lines"]] if found else []
    choices = [uci for uci in liked if uci in allowed] or allowed
    return next((uci for uci in choices if not came_up(board, uci)), choices[0])


def came_up(board: chess.Board, uci: str) -> bool:
    """Whether this move repeats a position, which tries nothing new."""
    board.push_uci(uci)
    repeated = board.is_repetition(2)
    board.pop()
    return repeated


async def judge(exercise: Exercise, moves: list[str]) -> dict:
    """The user's last move. A right one gets a reply, until `ended` says it's over."""
    if len(moves) % 2 == 0:
        raise Invalid("It isn't the other side's turn.")
    board = board_from(exercise, moves)
    mine, wins = not board.turn, exercise.goal == "win"

    reply, answer = None, None
    ended = ended_by_rule(board)
    if ended:
        result = "win" if ended == "checkmate" else "draw"
    else:
        answer = await asyncio.to_thread(ask, board.epd())
        result = OTHER_SIDE[answer["result"]]
    if WORTH[result] >= WORTH[exercise.goal] and not ended:
        if wins and is_finished(board, mine):
            ended = "finished"
        elif len(moves) // 2 + 1 >= ENOUGH[exercise.goal]:
            ended = "held"
        else:
            reply = await choose_reply(board, answer)
            board.push_uci(reply)
            ended = ended_by_rule(board)
            if ended:  # the other side can only get a draw this way
                result = "draw"
            elif wins and is_finished(board, mine):
                ended = "finished"
    elif not ended:
        ended = "slipped"
        reply = answer["moves"][0]["uci"]

    return {
        "result": result,  # for the user, after their move
        "kept": WORTH[result] >= WORTH[exercise.goal],
        "reply": reply,  # what punishes a move that gave the result away
        "ended": ended,
        "original": moves == [exercise.played],
    }


def right_moves(exercise: Exercise, moves: list[str]) -> list[str]:
    """The moves that keep the result, best first."""
    if len(moves) % 2:
        raise Invalid("It isn't your turn.")
    answer = ask(board_from(exercise, moves).epd())
    if WORTH[answer["result"]] < WORTH[exercise.goal]:
        raise Invalid("The result is already gone here.")
    return [move["uci"] for move in keeping(answer)]
