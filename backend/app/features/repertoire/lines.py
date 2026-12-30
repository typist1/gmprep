"""The saved moves, and the lines they make."""

from collections import Counter
from functools import lru_cache
from uuid import UUID

import chess
from fastapi import HTTPException
from psycopg import Connection

from ..openings import MAX_PLY, name_of

START = chess.Board().epd()
MAX_MOVES = 5000

FIRST_FIELDS = "array_to_string((string_to_array(m.fen_before, ' '))[1:4], ' ')"

MET = f"""
select {FIRST_FIELDS} as position, count(distinct m.game_id)::int as games
from public.user_games ug join public.moves m on m.game_id = ug.game_id and m.color = ug.color
where ug.user_id = %s and ug.color = %s and m.ply <= {MAX_PLY}
group by 1
"""

SAVE = """
insert into public.repertoire (user_id, position, move)
select %s, position, move from unnest(%s::text[], %s::text[]) as new (position, move)
on conflict (user_id, position) do update set move = excluded.move, saved_at = now()
where repertoire.move <> excluded.move
"""


# --- Positions, always the first four FEN fields ---


def _board(position: str) -> chess.Board:
    return chess.Board(f"{position} 0 1")


@lru_cache(maxsize=50_000)
def after_move(position: str, move: str) -> str:
    board = _board(position)
    board.push_uci(move)
    return board.epd()


@lru_cache(maxsize=20_000)
def replies(position: str) -> dict[str, str]:
    """Every legal move here, and the position after it."""
    return {move.uci(): after_move(position, move.uci()) for move in _board(position).legal_moves}


@lru_cache(maxsize=50_000)
def san_of(position: str, move: str) -> str:
    return _board(position).san(chess.Move.from_uci(move))


def is_over(position: str) -> bool:
    """Checkmate or stalemate, so there is nothing to answer."""
    return not any(_board(position).legal_moves)


def is_mine(position: str, color: str) -> bool:
    return position.split()[1] == color[0]


class Lines:
    """Follows the saved moves from the start. `mine` has the user's positions and `theirs`
    the opponent's, in the order to go through them: the most common reply first, and each
    line to its end before the next. A position met by several ways is listed once.
    `met` says how many games reached each of the user's positions.
    """

    def __init__(self, saved: dict[str, str], color: str, met: Counter | None = None):
        self.color = color
        self.saved = {at: move for at, move in saved.items() if is_mine(at, color)}
        self.mine: dict[str, list[str]] = {}
        self.theirs: dict[str, list[str]] = {}
        self.names: dict[str, str | None] = {}
        self.met = met or Counter()
        todo = [(START, [], None)] if color == "white" or self.answers(START) else []
        while todo:
            position, line, name = todo.pop()
            if position in self.names:
                continue
            found = name_of([position])
            self.names[position] = name = found[1] if found else name
            if is_mine(position, color):
                if position not in self.saved:  # only White's empty start
                    break
                self.mine[position] = line
            else:
                self.theirs[position] = line
            # The last one in is the next one out.
            for move in reversed(self.moves_at(position)):
                todo.append((after_move(position, move), [*line, move], name))

    def answers(self, position: str) -> list[str]:
        """The opponent's moves here that the user has a move against, most common first."""
        found = [(move, after) for move, after in replies(position).items() if after in self.saved]
        return [move for move, after in sorted(found, key=lambda row: (-self.met[row[1]], row[0]))]

    def moves_at(self, position: str) -> list[str]:
        """How the lines go on from here."""
        if is_mine(position, self.color):
            return [self.saved[position]]
        return self.answers(position)

    @property
    def aside(self) -> list[str]:
        """Positions with a saved move that no line leads to."""
        return [position for position in self.saved if position not in self.mine]


def load(conn: Connection, user_id: UUID) -> dict[str, str]:
    """The saved move in each position, for both colors."""
    rows = conn.execute(
        "select position, move from public.repertoire where user_id = %s", (user_id,)
    )
    return {row["position"]: row["move"] for row in rows}


def lines_of(conn: Connection, user_id: UUID, color: str) -> Lines:
    met = conn.execute(MET, (user_id, color))
    return Lines(load(conn, user_id), color, Counter({row["position"]: row["games"] for row in met}))


def cards(conn: Connection, user_id: UUID, color: str) -> list[dict]:
    """What to practice: every position in the lines with the user's move, in line order.

    `position` and `move` together are the stable key. See docs/features/repertoire.md.
    """
    return cards_of(lines_of(conn, user_id, color))


def cards_of(lines: Lines) -> list[dict]:
    color = lines.color
    return [
        {
            "color": color,
            "position": position,
            "move": lines.saved[position],
            "san": san_of(position, lines.saved[position]),
            "line": line,
            "name": lines.names[position],
            "games": lines.met[position],
        }
        for position, line in lines.mine.items()
    ]


# --- Saving ---


def checked(position: str, move: str | None) -> tuple[str, str | None]:
    """The position and move as they are stored. Raises ValueError for ones that can't be."""
    if len(position.split()) != 4:
        raise ValueError("That isn't a position.")
    board = _board(position)
    if not board.is_valid():
        raise ValueError("That position can't happen in a game.")
    return board.epd(), move and board.parse_uci(move).uci()


def save(conn: Connection, user_id: UUID, moves: dict[str, str | None]) -> list[dict]:
    """Saves checked moves and says what was there before, so it can be undone."""
    with conn.transaction():
        saved = load(conn, user_id)
        changed = {at: move for at, move in moves.items() if saved.get(at) != move}
        kept = {at: move for at, move in changed.items() if move}
        if len(saved) + len(kept) > MAX_MOVES:
            raise HTTPException(422, f"A repertoire can have up to {MAX_MOVES} moves.")
        conn.execute(
            "delete from public.repertoire where user_id = %s and position = any(%s)",
            (user_id, [at for at, move in changed.items() if not move]),
        )
        conn.execute(SAVE, (user_id, list(kept), list(kept.values())))
    return [{"position": at, "move": saved.get(at)} for at in changed]


def remove(conn: Connection, user_id: UUID, position: str) -> list[dict]:
    """Takes out the move here and the ones only it led to. Moves that another line still
    reaches stay, and so does everything that was set aside before."""
    saved = load(conn, user_id)
    if position not in saved:
        return []
    color = "white" if is_mine(position, "white") else "black"
    before = Lines(saved, color).mine
    after = Lines({at: move for at, move in saved.items() if at != position}, color).mine
    gone = {position, *(at for at in before if at not in after)}
    return save(conn, user_id, dict.fromkeys(gone))
