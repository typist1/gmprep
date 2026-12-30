"""Which tactic a mistake missed or allowed, read from the lines pass 2 saved.

No engine and no guessing: a tactic only counts if the saved line shows it winning a piece
or mating. Most mistakes are quieter than that and get no tag. How each kind was checked
is in docs/features/motifs.md.
"""

from collections import defaultdict
from functools import lru_cache
from uuid import UUID

import chess
from psycopg import Connection

from ..kept import ByGame
from .clarity import VALUES

# The kinds as Insights counts them, and the names of their puzzle sets.
FAMILIES = {
    "hanging": ("hanging",),
    "fork": ("fork",),
    "pin": ("pin", "skewer"),
    "discovered": ("discovered",),
    "defender": ("defender", "deflection"),
    "trapped": ("trapped",),
    "mate": ("mate", "back-rank"),
    "promotion": ("promotion",),
}
FAMILY = {kind: family for family, kinds in FAMILIES.items() for kind in kinds}

GAIN = 2  # points of material, where a pawn is 1
BIG = 3  # a tactic is never about winning just a pawn
KING = 100  # worth more than anything it gets compared with
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)

QUICK_MATE = 3  # moves, as long as the saved lines get

MISTAKES = """
select mi.id, m.game_id, m.fen_before, m.uci, mi.top_moves #> '{0,line}' as best_line,
  mi.punishing_line, p.fen_before as fen_earlier
from public.user_games ug
join public.moves m on m.game_id = ug.game_id and m.color = ug.color
join public.mistakes mi on mi.move_id = m.id
left join public.moves p on p.game_id = m.game_id and p.ply = m.ply - 1
where ug.user_id = %(user_id)s and ug.game_id = any(%(games)s)
"""

# The columns tactics() reads, in its order.
INPUTS = "fen_before uci top_moves punishing_line fen_earlier".split()

# FEN's first field with a dot for each empty square, so a square is one character of it.
SQUARES = "replace(split_part(m.fen_before, ' ', 1), '/', '')"
for _count in range(1, 9):
    SQUARES = f"replace({SQUARES}, '{_count}', '{'.' * _count}')"

# The user's moves where Stockfish wanted to take a piece. free_piece() checks the rest.
CAPTURES = f"""
select m.fen_before, m.best_move, m.label, p.fen_before as fen_earlier
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
left join public.moves p on p.game_id = m.game_id and p.ply = m.ply - 1
where ug.user_id = %(user_id)s and g.status = 'second' and m.label is not null
  and m.win_before between 10 and 90 and m.best_move is not null
  and lower(substr({SQUARES}, (8 - substr(m.best_move, 4, 1)::int) * 8
    + ascii(substr(m.best_move, 3, 1)) - 96, 1)) in ('n', 'b', 'r', 'q') {{where}}
"""

MATES = f"""
select count(*)::int as chances, count(*) filter (where after >= 0)::int as found from (
  select m.mate_before * side.sign as before, m.mate_after * side.sign as after
  from public.user_games ug
  join public.games g on g.id = ug.game_id
  join public.moves m on m.game_id = g.id and m.color = ug.color
  cross join lateral (select case m.color when 'white' then 1 else -1 end as sign) side
  where ug.user_id = %(user_id)s and g.status = 'second' and m.label is not null {{where}}
) mine where before between 1 and {QUICK_MATE}
"""


def tactics(
    fen_before: str,
    uci: str,
    top_moves: list[dict] | None,
    punishing_line: list[str] | None,
    fen_earlier: str | None,
) -> dict:
    """What a move missed and what it allowed, each None if there's nothing to name.
    `fen_earlier` is the position one move earlier."""
    best = tuple(top_moves[0]["line"]) if top_moves else ()
    missed, allowed = _find(fen_before, uci, best, tuple(punishing_line or ()), fen_earlier)
    return {"missed": missed, "allowed": allowed}


def _of_row(row: dict) -> dict:
    """Only the best move's line is read, to download less."""
    top_moves = [{"line": row["best_line"]}] if row["best_line"] else None
    return tactics(row["fen_before"], row["uci"], top_moves, row["punishing_line"], row["fen_earlier"])


_kept = ByGame(MISTAKES, _of_row)


def for_user(conn: Connection, user_id: UUID) -> dict[int, dict]:
    """The tactics of every checked mistake of this user by its id, inaccuracies included."""
    return _kept.load(conn, user_id)


def by_family(found: dict[int, dict]) -> dict[str, list[int]]:
    """The mistakes in each puzzle set, whether the tactic was missed or allowed."""
    sets = defaultdict(set)
    for id, both in found.items():
        for tactic in both.values():
            if tactic:
                sets[FAMILY[tactic["kind"]]].add(id)
    return {family: sorted(sets[family]) for family in FAMILIES}


def ids_of(conn: Connection, user_id: UUID, family: str) -> list[int]:
    return by_family(for_user(conn, user_id))[family]


def chances(conn: Connection, where: str, values: dict) -> dict[str, dict]:
    """How often the user found the two kinds that can be told without a saved line:
    a piece that was free to take, and a short mate. `where` is from PuzzleFilter."""
    free = [
        row["label"] == "good"
        for row in conn.execute(CAPTURES.format(where=where), values)
        if free_piece(row["fen_before"], row["best_move"], row["fen_earlier"])
    ]
    return {
        "free": {"chances": len(free), "found": sum(free)},
        "mate": conn.execute(MATES.format(where=where), values).fetchone(),
    }


@lru_cache(maxsize=50_000)
def free_piece(fen: str, uci: str, fen_earlier: str | None) -> bool:
    """Whether this move simply wins a piece, and isn't just taking back."""
    line = Line(chess.Board(fen), (uci,))
    won = exchange(line.boards[0], line.moves[0])
    return line.leads[0] + won - _start(line.boards[0], fen_earlier) >= GAIN and bool(free(line, 0))


@lru_cache(maxsize=50_000)
def _find(
    fen: str,
    uci: str,
    best_line: tuple[str, ...],
    punishing_line: tuple[str, ...],
    fen_earlier: str | None,
) -> tuple[dict | None, dict | None]:
    if not best_line or not punishing_line:
        return None, None
    board = chess.Board(fen)
    me = board.turn
    best, played = Line(board, best_line), Line(board, (uci, *punishing_line))
    after = Line(played.boards[1], punishing_line)
    # Without this much between them, the tactic was there either way or isn't the point.
    matters = best.end(me) - played.end(me) >= GAIN
    return (
        best.tactic(_start(board, fen_earlier)) if best.mates or matters else None,
        after.tactic(lead(board, not me)) if after.mates or matters else None,
    )


def _start(board: chess.Board, fen_earlier: str | None) -> int:
    """The lead of whoever moves. If their piece was just taken it's the one before that,
    so taking back doesn't count as winning something."""
    now = lead(board, board.turn)
    return max(now, lead(chess.Board(fen_earlier), board.turn)) if fen_earlier else now


def value(piece: chess.Piece) -> int:
    return VALUES.get(piece.piece_type, KING)


def lead(board: chess.Board, side: chess.Color) -> int:
    return sum(
        worth * (len(board.pieces(piece, side)) - len(board.pieces(piece, not side)))
        for piece, worth in VALUES.items()
    )


class Line:
    """A saved line, with the board before each move and after the last one. The tactics in
    it are for the side that moves first."""

    def __init__(self, board: chess.Board, moves: tuple[str, ...]):
        self.boards = [board]
        self.moves = [chess.Move.from_uci(uci) for uci in moves]
        for move in self.moves:
            board = board.copy(stack=False)
            board.push(move)
            self.boards.append(board)
        self.side = self.boards[0].turn
        self.leads = [lead(board, self.side) for board in self.boards]
        self.mates = len(moves) % 2 == 1 and board.is_checkmate()

    def end(self, side: chess.Color) -> int:
        """The lead once the other side has answered, so half a trade doesn't count."""
        found = self.leads[len(self.moves) // 2 * 2]
        return found if side == self.side else -found

    def tactic(self, start: int) -> dict | None:
        """The first one that wins something. `start` is the lead the line has to beat."""
        if self.mates:
            kind = "back-rank" if back_rank(self.boards[-1]) else "mate"
            return self.told(0, {"kind": kind, "moves": (len(self.moves) + 1) // 2})
        if self.end(self.side) - start < GAIN:
            return None
        for at in range(0, len(self.moves) - 1, 2):
            if self.end(self.side) - self.leads[at] < GAIN:
                continue
            for look in LOOKS:
                if found := look(self, at):
                    return self.told(at, found)
        return None

    def told(self, at: int, found: dict) -> dict:
        """For the page: the move, how many of that side's moves come first, and names
        instead of squares."""
        names = [
            chess.piece_name(self.boards[at].piece_type_at(square))
            for square in found.get("pieces", ())
        ]
        return found | {"san": self.boards[at].san(self.moves[at]), "later": at // 2, "pieces": names}

    def takes(self, at: int, square: int, by: int | None = None) -> bool:
        """Whether that move takes something on `square`, with the piece on `by` if given."""
        if at >= len(self.moves):
            return False
        move, board = self.moves[at], self.boards[at]
        return (
            move.to_square == square
            and board.piece_at(square) is not None
            and by in (None, move.from_square)
        )

    def wins(self, at: int, square: int, by: int | None = None) -> bool:
        """Whether the piece on `square` after move `at` is taken there by one of this
        side's next two moves."""
        piece = self.boards[at + 1].piece_at(square)
        return any(
            self.takes(later, square, by) and self.boards[later].piece_at(square) == piece
            for later in (at + 2, at + 4)
        )


# What each kind means. They get the line and the number of the move that would be the
# tactic, and give the squares of the pieces it's about, as they were before that move.


def free(line: Line, at: int) -> dict | None:
    """A piece that can simply be taken. Only right away: later in a line, something else
    made it possible."""
    move, board, after = line.moves[at], line.boards[at], line.boards[at + 1]
    taken = board.piece_at(move.to_square)
    if at or not taken or value(taken) < BIG or exchange(board, move) < GAIN:
        return None
    by = board.piece_at(move.from_square)
    if not after.attackers(after.turn, move.to_square):
        how = "loose"
    elif not any(_takers(after, move.to_square)):
        return None  # a pinned piece protects it, which pin() explains
    else:
        how = "cheap" if value(taken) - value(by) >= GAIN else "short"
    return {
        "kind": "hanging", "how": how, "pieces": [move.to_square],
        "by": chess.piece_name(by.piece_type),
    }


def pin(line: Line, at: int) -> dict | None:
    """Pinning a piece and winning it, attacking one that is pinned, or taking something
    that only pinned pieces protect."""
    move, before, board = line.moves[at], line.boards[at], line.boards[at + 1]
    square, them = move.to_square, not line.side
    mine, king = board.piece_at(square), board.king(them)

    taken = before.piece_at(square)
    if taken and value(taken) >= BIG and not any(_takers(board, square)):
        guards = board.attackers(them, square)
        if guards and all(board.is_pinned(them, guard) for guard in guards):
            return {"kind": "pin", "how": "guard", "pieces": [square, min(guards), king]}

    for front in _attacked(board, square):
        if value(board.piece_at(front)) < BIG or not line.wins(at, front):
            continue
        back = _behind(board, square, front)
        if (
            back is not None
            and value(board.piece_at(front)) < value(board.piece_at(back))
            and loose(board, back, mine)
            and _behind(before, move.from_square, front) != back
        ):
            return {"kind": "pin", "how": "new", "pieces": [front, back]}
        if before.is_pinned(them, front) and board.is_pinned(them, front):
            return {"kind": "pin", "how": "attack", "pieces": [front, king]}
    return None


def fork(line: Line, at: int) -> dict | None:
    """One piece attacking two at once, and taking one of them."""
    move, before, board = line.moves[at], line.boards[at], line.boards[at + 1]
    mine, old = board.piece_at(move.to_square), before.attacks(move.from_square)
    hit = [
        square
        for square in _attacked(board, move.to_square)
        if square not in old
        and value(board.piece_at(square)) >= BIG
        and loose(board, square, mine)
    ]
    if len(hit) < 2 or not any(line.wins(at, square, move.to_square) for square in hit):
        return None
    return {"kind": "fork", "pieces": sorted(hit, key=lambda s: -value(board.piece_at(s)))}


def skewer(line: Line, at: int) -> dict | None:
    """Attacking a piece that moves away and leaves the one behind it."""
    move, board = line.moves[at], line.boards[at + 1]
    square = move.to_square
    for front in _attacked(board, square):
        back = _behind(board, square, front)
        if (
            back is not None
            and value(board.piece_at(front)) >= value(board.piece_at(back)) >= BIG
            and loose(board, front, board.piece_at(square))
            and line.moves[at + 1].from_square == front
            and line.takes(at + 2, back, square)
        ):
            return {"kind": "skewer", "pieces": [front, back]}
    return None


def discovered(line: Line, at: int) -> dict | None:
    """Moving out of the way of another piece, which then attacks something."""
    move, before, board = line.moves[at], line.boards[at], line.boards[at + 1]
    for slider in chess.SquareSet(board.occupied_co[line.side]):
        if slider == move.to_square or board.piece_type_at(slider) not in SLIDERS:
            continue
        for target in _attacked(board, slider):
            opened = move.from_square in chess.SquareSet.between(slider, target)
            piece = board.piece_at(target)
            if not opened or value(piece) < BIG or not loose(board, target, board.piece_at(slider)):
                continue
            if piece.piece_type == chess.KING:
                # The check gives the moved piece time to take something.
                gains = before.is_capture(move) or (
                    at + 2 < len(line.moves)
                    and line.takes(at + 2, line.moves[at + 2].to_square, move.to_square)
                )
            else:
                gains = line.takes(at + 2, target, slider)
            if gains:
                return {"kind": "discovered", "pieces": [slider, target]}
    return None


def defender(line: Line, at: int) -> dict | None:
    """Taking the only piece that protected another one, or pulling it away."""
    if at + 2 >= len(line.moves):
        return None
    move, reply, take = line.moves[at : at + 3]
    before, them = line.boards[at], not line.side
    target = take.to_square
    piece = before.piece_at(target)
    if (
        target == move.to_square
        or not piece
        or value(piece) < BIG
        or piece != line.boards[at + 2].piece_at(target)
        or not before.is_legal(take)  # attacked all along, but it was protected
        or line.boards[at + 3].attackers(them, target)
    ):
        return None
    guards = list(before.attackers(them, target))
    if guards == [move.to_square]:
        return {"kind": "defender", "pieces": [guards[0], target]}
    if guards == [reply.from_square] and reply.to_square == move.to_square:
        return {"kind": "deflection", "pieces": [guards[0], target]}
    return None


def trapped(line: Line, at: int) -> dict | None:
    """Attacking a piece that has nowhere safe to go."""
    before, board = line.boards[at], line.boards[at + 1]
    if board.is_check():
        return None  # it can't move for another reason
    for square in chess.SquareSet(board.occupied_co[not line.side]):
        piece = board.piece_at(square)
        if (
            BIG <= value(piece) < KING
            and before.piece_at(square) == piece
            and _in_danger(board, square)
            and not _in_danger(before, square)
            and not any(_escapes(board, m) for m in board.legal_moves if m.from_square == square)
            and _caught(line, at, square)
        ):
            return {"kind": "trapped", "pieces": [square]}
    return None


def promotion(line: Line, at: int) -> dict | None:
    """A pawn that gets through and stays on the board."""
    if not line.moves[at].promotion or _caught(line, at, line.moves[at].to_square):
        return None
    return {"kind": "promotion"}


# The order decides which one is named when several fit: the simplest first.
LOOKS = (free, pin, fork, skewer, discovered, defender, trapped, promotion)


def back_rank(board: chess.Board) -> bool:
    """Checkmate along the last rank, with the king shut in by its own pieces."""
    them = board.turn
    king, rank = board.king(them), 0 if them == chess.WHITE else 7
    along = any(
        chess.square_rank(checker) == rank and board.piece_type_at(checker) in SLIDERS
        for checker in board.checkers()
    )
    ahead = [square for square in board.attacks(king) if chess.square_rank(square) != rank]
    return (
        chess.square_rank(king) == rank
        and along
        and sum(board.color_at(square) == them for square in ahead) >= 2
    )


def loose(board: chess.Board, square: int, attacker: chess.Piece) -> bool:
    """Whether taking this piece with `attacker` would win something."""
    piece = board.piece_at(square)
    return value(piece) > value(attacker) or not board.attackers(piece.color, square)


def exchange(board: chess.Board, move: chess.Move) -> int:
    """What a capture wins once both sides have taken all they want to on that square."""
    after = board.copy(stack=False)
    after.push(move)
    back = min(
        _takers(after, move.to_square),
        key=lambda reply: value(after.piece_at(reply.from_square)),
        default=None,
    )
    return value(board.piece_at(move.to_square)) - (max(0, exchange(after, back)) if back else 0)


def _takers(board: chess.Board, square: int):
    return (move for move in board.generate_legal_captures() if move.to_square == square)


def _attacked(board: chess.Board, square: int) -> chess.SquareSet:
    """The other side's pieces that the one on `square` attacks."""
    return board.attacks(square) & board.occupied_co[not board.color_at(square)]


def _behind(board: chess.Board, slider: int, front: int) -> int | None:
    """The piece of the same side right behind `front`, as seen by the piece on `slider`."""
    if board.piece_type_at(slider) not in SLIDERS or front not in board.attacks(slider):
        return None
    past = [
        square
        for square in chess.SquareSet.ray(slider, front) & board.occupied
        if front in chess.SquareSet.between(slider, square)
    ]
    back = min(past, key=lambda square: chess.square_distance(front, square), default=None)
    same = back is not None and board.color_at(back) == board.color_at(front)
    return back if same else None


def _in_danger(board: chess.Board, square: int) -> bool:
    attackers = board.attackers(not board.color_at(square), square)
    return any(loose(board, square, board.piece_at(attacker)) for attacker in attackers)


def _escapes(board: chess.Board, move: chess.Move) -> bool:
    """Whether a piece gets away with this move, or at least takes enough with it."""
    taken = board.piece_at(move.to_square)
    if taken and value(taken) >= value(board.piece_at(move.from_square)) - 1:
        return True
    after = board.copy(stack=False)
    after.push(move)
    return not _in_danger(after, move.to_square)


def _caught(line: Line, at: int, square: int) -> bool:
    """Whether the piece on `square` is taken after move `at`, wherever it goes."""
    for move in line.moves[at + 1 :]:
        if move.from_square == square:
            square = move.to_square
        elif move.to_square == square:
            return True
    return False
