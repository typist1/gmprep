"""Finds the hard positions in a user's games. The worker does this when nothing else waits."""

import chess
import chess.engine
from psycopg import Connection
from psycopg.types.json import Jsonb

from ...analysis.engine import line_from
from ...analysis.evaluation import CLOSE_ENOUGH

LINES = 6
SECONDS = 25  # for one position
QUICK = range(2, 9)  # depths that stand for a quick look
MOST_ANSWERS = 2
FEWEST_MOVES = 10  # legal ones
DECIDED = (25, 90)  # win % with the best move
# Looking on is a waste of time once this many moves are this close, by depth.
GIVE_UP = {12: 2, 14: 3}
TOO_MANY = 4

# The newest game with a side that wasn't searched yet.
NEXT = """
select g.id as game_id, ug.color
from public.user_games ug join public.games g on g.id = ug.game_id
where g.status = 'second' and not exists (
  select 1 from public.hard_searches s where s.game_id = g.id and s.color = ug.color)
order by g.date_played desc nulls last, g.id desc, ug.color
limit 1
"""

# Good moves too, or being asked would say that the game went wrong here.
CANDIDATES = """
select m.id, m.fen_before, before.uci as last_move
from public.moves m join public.moves before on before.game_id = m.game_id and before.ply = m.ply - 1
where m.game_id = %(game_id)s and m.color = %(color)s and m.ply >= 16
  and m.win_before between 20 and 80
order by m.ply
"""

# By depth: the best lines, best first.
Depths = dict[int, list[dict]]


def next_to_search(conn: Connection) -> dict | None:
    return conn.execute(NEXT).fetchone()


def answers(lines: list[dict], close: float = CLOSE_ENOUGH) -> set[str]:
    """The moves about as good as the best one."""
    best = max(line["win"] for line in lines)
    return {line["move"] for line in lines if best - line["win"] <= close}


def _quick_leaders(depths: Depths) -> list[str]:
    return [depths[depth][0]["move"] for depth in QUICK if depth in depths]


def hopeless(depths: Depths, depth: int) -> bool:
    """Whether it's clear before the end that a position isn't hard."""
    lines = depths[depth]
    if len(answers(lines, GIVE_UP[depth])) >= TOO_MANY:
        return True
    right = answers(lines)
    return len(right) <= MOST_ANSWERS and all(move in right for move in _quick_leaders(depths))


def is_hard(depths: Depths, last_move: str) -> bool:
    """One or two right moves, which a quick look mostly doesn't prefer."""
    if not depths or not _quick_leaders(depths):
        return False
    lines = depths[max(depths)]
    best, right = max(lines, key=lambda line: line["win"]), answers(lines)
    if len(right) > MOST_ANSWERS or not DECIDED[0] <= best["win"] <= DECIDED[1]:
        return False
    if best["move"][2:4] == last_move[2:4]:
        return False  # takes the piece that just moved
    leaders = _quick_leaders(depths)
    if sum(move in right for move in leaders) > len(leaders) / 2:
        return False
    settled = max(depths)
    for depth in sorted(depths, reverse=True):
        if depths[depth][0]["move"] not in right:
            break
        settled = depth
    return settled >= QUICK.stop - 1


def look(engine, board: chess.Board, depth: int) -> Depths:
    """The best lines at every depth, with `win` from the mover's side."""
    expected = min(LINES, board.legal_moves.count())
    depths: Depths = {}
    now: dict[int, dict] = {}
    at = 0
    limit = chess.engine.Limit(depth=depth, time=SECONDS)
    with engine.analysis(board, limit, multipv=LINES, game=object()) as search:
        for info in search:
            if not info.get("pv") or "score" not in info or "depth" not in info:
                continue
            if "lowerbound" in info or "upperbound" in info:
                continue
            if info["depth"] != at:
                at, now = info["depth"], {}
            now[info.get("multipv", 1)] = line_from(info, board, board.turn)
            if len(now) == expected:
                depths[at] = [now[rank] for rank in sorted(now)]
                if at in GIVE_UP and hopeless(depths, at):
                    return {}
    return depths


def search(conn: Connection, engine, side: dict, depth: int) -> int:
    """Searches one side of one game and saves what it found. Returns how many."""
    found = []
    for move in conn.execute(CANDIDATES, side).fetchall():
        board = chess.Board(move["fen_before"])
        if board.is_check() or board.legal_moves.count() < FEWEST_MOVES:
            continue
        depths = look(engine, board, depth)
        if is_hard(depths, move["last_move"]):
            lines = sorted(depths[max(depths)], key=lambda line: -line["win"])
            found.append((move["id"], max(depths), Jsonb(lines)))
    with conn.transaction():
        for row in found:
            conn.execute(
                "insert into public.hard_positions (move_id, depth, top_moves)"
                " values (%s, %s, %s) on conflict (move_id) do nothing", row,
            )
        mark_searched(conn, side)
    return len(found)


def mark_searched(conn: Connection, side: dict) -> None:
    conn.execute(
        "insert into public.hard_searches (game_id, color) values (%(game_id)s, %(color)s)"
        " on conflict do nothing", side,
    )
