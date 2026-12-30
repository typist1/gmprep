"""Whether a mistake was obvious or subtle. The rule needs no engine: it reads the
evals pass 2 saved at each depth, and the material on the board in the saved lines."""

from functools import lru_cache
from statistics import fmean, median
from typing import Literal
from uuid import UUID

import chess
from psycopg import Connection

from ..kept import ByGame

Clarity = Literal["obvious", "subtle"]

# Depths where a quick look or a longer think would find it. Stockfish's evals jump
# around from one depth to the next, so each range is averaged.
EARLY, LATE = range(1, 7), range(6, 11)
SEEN = 0.5  # share of the final loss that has to show up
MATERIAL = 2  # points, where a pawn is 1
QUICK_MATE = 2  # moves
PLIES = 6  # as long as the saved lines get

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def _gap_sql(depths: range) -> str:
    """The same average as _gap, worked out by the database to send less."""
    return f"""(select round(avg((mi.eval_by_depth #>> array['before', depth::text, 'win'])::numeric
    - (mi.eval_by_depth #>> array['after', depth::text, 'win'])::numeric), 4)::float8
  from generate_series({depths[0]}, {depths[-1]}) as depth)"""


MISTAKES = f"""
select mi.id, m.game_id, m.fen_before, m.uci, m.win_lost, m.mate_before, m.mate_after,
  mi.top_moves #> '{{0,line}}' as best_line, mi.punishing_line,
  {_gap_sql(EARLY)} as early, {_gap_sql(LATE)} as late
from public.user_games ug
join public.moves m on m.game_id = ug.game_id and m.color = ug.color
join public.mistakes mi on mi.move_id = m.id
where ug.user_id = %(user_id)s and ug.game_id = any(%(games)s)
"""


# The columns classify() reads, in its order.
INPUTS = (
    "fen_before uci win_lost mate_before mate_after top_moves punishing_line eval_by_depth"
).split()


def classify(
    fen_before: str,
    uci: str,
    win_lost: float | None,
    mate_before: int | None,
    mate_after: int | None,
    top_moves: list[dict] | None,
    punishing_line: list[str] | None,
    eval_by_depth: dict | None,
) -> Clarity | None:
    """None means neither: it's in between, or there isn't enough saved to say."""
    return _classify(
        fen_before,
        uci,
        win_lost,
        mate_before,
        mate_after,
        tuple(top_moves[0]["line"]) if top_moves else (),
        tuple(punishing_line or ()),
        _gap(eval_by_depth, EARLY),
        _gap(eval_by_depth, LATE),
    )


def for_user(conn: Connection, user_id: UUID) -> dict[int, Clarity | None]:
    """Every checked mistake of this user by its id, inaccuracies included."""
    return _kept.load(conn, user_id)


def ids_of(conn: Connection, user_id: UUID, wanted: Clarity) -> list[int]:
    return [id for id, clarity in for_user(conn, user_id).items() if clarity == wanted]


def _gap(eval_by_depth: dict | None, depths: range) -> float | None:
    """How much worse the played move looked than the best one, on average."""
    before, after = ((eval_by_depth or {}).get(side) or {} for side in ("before", "after"))
    both = [str(depth) for depth in depths if str(depth) in before and str(depth) in after]
    if not both:
        return None
    return round(fmean(before[depth]["win"] - after[depth]["win"] for depth in both), 4)


@lru_cache(maxsize=50_000)
def _classify(
    fen: str,
    uci: str,
    win_lost: float | None,
    mate_before: int | None,
    mate_after: int | None,
    best_line: tuple[str, ...],
    punishing_line: tuple[str, ...],
    early: float | None,
    late: float | None,
) -> Clarity | None:
    if win_lost is None or win_lost < 5 or not best_line or early is None:
        return None
    needed = win_lost * SEEN
    board = chess.Board(fen)
    damage = _quick_mate(board.turn, mate_before, mate_after) or (
        _material_lost(board, uci, best_line, punishing_line) >= MATERIAL
    )
    if early >= needed:
        return "obvious" if damage else None  # a quiet loss only looks easy to Stockfish
    if damage or late is None or late >= needed:
        return None
    return "subtle"


def _of_row(row: dict) -> Clarity | None:
    return _classify(
        row["fen_before"],
        row["uci"],
        row["win_lost"],
        row["mate_before"],
        row["mate_after"],
        tuple(row["best_line"] or ()),
        tuple(row["punishing_line"]),
        row["early"],
        row["late"],
    )


_kept = ByGame(MISTAKES, _of_row)


def _quick_mate(mover: chess.Color, before: int | None, after: int | None) -> bool:
    """Whether the move missed a short mate or allowed one."""
    side = 1 if mover == chess.WHITE else -1
    missed = before is not None and 0 < before * side <= QUICK_MATE
    allowed = after is not None and 0 < -after * side <= QUICK_MATE
    return missed or allowed


def _material_lost(
    board: chess.Board, uci: str, best_line: tuple[str, ...], punishing_line: tuple[str, ...]
) -> float:
    """How much more material the best line has than the played one, move for move.
    The median ignores trades that are only half done."""
    best = _balances(board, best_line)
    played = _balances(board, (uci, *punishing_line))
    return median(b - p for b, p in zip(best[1:], played[1:]))


def _balances(board: chess.Board, line: tuple[str, ...]) -> list[int]:
    """The mover's material lead after each move. A short line keeps its last value."""
    mover, board = board.turn, board.copy(stack=False)
    leads = []
    for uci in line[:PLIES]:
        board.push_uci(uci)
        leads.append(
            sum(
                value * (len(board.pieces(piece, mover)) - len(board.pieces(piece, not mover)))
                for piece, value in VALUES.items()
            )
        )
    return leads + leads[-1:] * (PLIES - len(leads))
