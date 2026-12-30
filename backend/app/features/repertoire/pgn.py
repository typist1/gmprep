"""Lines as PGN, and back."""

import io
from collections import Counter
from uuid import UUID

import chess
import chess.pgn
from psycopg import Connection

from ...errors import Invalid
from .lines import MAX_MOVES, Lines, is_mine, load, save

MAX_LINE = 60  # plies read from each line


def to_pgn(lines: Lines) -> str:
    """One game with every line as a variation. Where two ways meet, the moves
    after that are only written once."""
    game = chess.pgn.Game()
    game.headers.clear()
    game.headers["Event"] = f"My repertoire as {lines.color.capitalize()}"
    game.headers["Result"] = "*"
    nodes = {(): game}
    places = [*lines.mine.items(), *lines.theirs.items()]
    # Shortest first, so the way to each position is always there already.
    for position, line in sorted(places, key=lambda place: len(place[1])):
        for move in lines.moves_at(position):
            node = nodes[tuple(line)].add_variation(chess.Move.from_uci(move))
            nodes[*line, move] = node
    return f"{game}\n"


def from_pgn(text: str, color: str) -> tuple[dict[str, str], dict[str, int]]:
    """The user's move in each position, and what couldn't be used. Where the text has
    several moves for the user, the first one counts."""
    moves, skipped = {}, Counter()
    source = io.StringIO(text)
    while game := chess.pgn.read_game(source):
        try:
            usual = game.board() == chess.Board()
        except ValueError:  # a start position or a variant that can't be read
            usual = False
        if not usual:
            skipped["starts"] += 1
            continue
        skipped["broken"] += bool(game.errors)
        todo = [(game, game.board())]
        while todo:
            node, board = todo.pop()
            if node.ply() >= MAX_LINE:
                continue
            position = board.epd()
            children = [child for child in node.variations if child.move]  # no "--" passes
            if is_mine(position, color) and children:
                moves.setdefault(position, children[0].move.uci())
                skipped["others"] += sum(child.move.uci() != moves[position] for child in children)
            for child in reversed(children):
                after = board.copy(stack=False)
                after.push(child.move)
                todo.append((child, after))
        if len(moves) > MAX_MOVES:
            break
    return moves, skipped


def add_pgn(conn: Connection, user_id: UUID, text: str, color: str) -> dict:
    """Adds the lines of a PGN. Never changes a move the user already chose, and leaves out
    the moves that could only follow a different choice."""
    moves, skipped = from_pgn(text, color)
    if not moves:
        raise Invalid("There are no lines from the start of a game in this text.")
    saved = load(conn, user_id)
    new = {at: move for at, move in moves.items() if at not in saved}
    reached = Lines({**new, **saved}, color).mine
    before = save(conn, user_id, {at: move for at, move in new.items() if at in reached})
    return {
        "before": before,
        "different": sum(saved.get(at, move) != move for at, move in moves.items()),
        "left_out": len(new) - len(before),
        "others": skipped["others"],
        "unreadable": skipped["starts"] + skipped["broken"],
    }
