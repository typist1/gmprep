"""The chess formulas used by analysis. No engine or database here."""

import math
from statistics import fmean, pstdev

import chess

WIN_MULTIPLIER = -0.00368208
CP_CEILING = 1000  # Lichess caps evals at 10 pawns when it works out accuracy


def win_from_cp(cp: int) -> float:
    return 50 + 50 * (2 / (1 + math.exp(WIN_MULTIPLIER * cp)) - 1)


def white_win(cp: int | None, mate: int | None, white_to_move: bool) -> float:
    """White's win %. `cp` and `mate` are from White's side.

    mate = 0 means the side to move has just been checkmated.
    """
    if mate is not None:
        white_wins = mate > 0 or (mate == 0 and not white_to_move)
        return 100.0 if white_wins else 0.0
    return win_from_cp(cp)


def label_for(win_lost: float) -> str:
    if win_lost >= 15:
        return "blunder"
    if win_lost >= 10:
        return "mistake"
    if win_lost >= 5:
        return "inaccuracy"
    return "good"


# A tried move counts as right if it keeps nearly all of what the best move does.
CLOSE_ENOUGH = 5


def judge(best_win: float, win: float) -> tuple[bool, str | None]:
    """(is it right, label if not). Both are win % from the mover's side."""
    lost = max(0.0, best_win - win)
    return (True, None) if lost <= CLOSE_ENOUGH else (False, label_for(lost))


def clearly_worse(best_win: float, win: float, depth: int) -> bool:
    """Whether a move is so far behind that looking deeper is a waste of time."""
    return depth >= 12 and best_win - win >= 25


# --- Accuracy: port of lila's AccuracyPercent.scala ---


def move_accuracy(before: float, after: float) -> float:
    if after >= before:
        return 100.0
    raw = 103.1668100711649 * math.exp(-0.04354415386753951 * (before - after))
    return min(100.0, max(0.0, raw - 3.166924740191411 + 1))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def accuracy_win(cp: int | None, mate: int | None, white_to_move: bool) -> float:
    """Like white_win, but capped at 10 pawns the way Lichess does it."""
    if mate is not None:
        cp = CP_CEILING if white_win(None, mate, white_to_move) == 100 else -CP_CEILING
    return win_from_cp(int(_clamp(cp, -CP_CEILING, CP_CEILING)))


def game_accuracy(wins: list[float]) -> tuple[float | None, float | None]:
    """(White, Black) from White's win % at every position, starting position included."""
    size = int(_clamp((len(wins) - 1) // 10, 2, 8))
    windows = [wins[:size]] * (min(size, len(wins)) - 2)
    windows += [wins[i : i + size] for i in range(max(1, len(wins) - size + 1))]
    weights = [_clamp(pstdev(window), 0.5, 12) for window in windows]

    sides: tuple[list, list] = ([], [])
    for index, (before, after, weight) in enumerate(zip(wins, wins[1:], weights)):
        black = index % 2
        accuracy = move_accuracy(after, before) if black else move_accuracy(before, after)
        sides[black].append((accuracy, weight))
    return _side_accuracy(sides[0]), _side_accuracy(sides[1])


def _side_accuracy(moves: list[tuple[float, float]]) -> float | None:
    if not moves:
        return None
    weighted = sum(a * w for a, w in moves) / sum(w for _, w in moves)
    harmonic = len(moves) / sum(1 / max(1.0, a) for a, _ in moves)
    return fmean((weighted, harmonic))


# --- Phase: port of scalachess's Divider.scala ---


def _majors_and_minors(board: chess.Board) -> int:
    return chess.popcount(board.occupied & ~(board.kings | board.pawns))


def _backrank_sparse(board: chess.Board) -> bool:
    white = chess.popcount(chess.BB_RANK_1 & board.occupied_co[chess.WHITE])
    black = chess.popcount(chess.BB_RANK_8 & board.occupied_co[chess.BLACK])
    return white < 4 or black < 4


def _region_score(y: int, white: int, black: int) -> int:
    match white, black:
        case 0, 1:
            return 1 + y
        case 0, 2:
            return 2 + (6 - y) if y < 6 else 0
        case 0, (3 | 4):
            return 3 + (7 - y) if y < 7 else 0
        case 1, 0:
            return 1 + (8 - y)
        case 1, 1:
            return 5 + abs(4 - y)
        case 1, 2:
            return 4 + (7 - y)
        case 1, 3:
            return 5 + (7 - y)
        case 2, 0:
            return 2 + (y - 2) if y > 2 else 0
        case 2, 1:
            return 4 + (y - 1)
        case 2, 2:
            return 7
        case (3 | 4), 0:
            return 3 + (y - 1) if y > 1 else 0
        case 3, 1:
            return 5 + (y - 1)
    return 0


def _mixedness(board: chess.Board) -> int:
    white, black = board.occupied_co[chess.WHITE], board.occupied_co[chess.BLACK]
    total = 0
    for y in range(7):
        for x in range(7):
            region = 0x0303 << (x + 8 * y)
            total += _region_score(
                y + 1, chess.popcount(white & region), chess.popcount(black & region)
            )
    return total


def move_phases(boards: list[chess.Board]) -> list[str]:
    """`boards` is every position including the first and last. One phase per move,
    taken from the position the move was played in."""
    middle = next(
        (
            i
            for i, board in enumerate(boards)
            if _majors_and_minors(board) <= 10 or _backrank_sparse(board) or _mixedness(board) > 150
        ),
        None,
    )
    end = None
    if middle is not None:
        end = next((i for i, board in enumerate(boards) if _majors_and_minors(board) <= 6), None)

    def phase(index: int) -> str:
        if end is not None and index >= end:
            return "endgame"
        if middle is not None and index >= middle:
            return "middlegame"
        return "opening"

    return [phase(index) for index in range(len(boards) - 1)]
