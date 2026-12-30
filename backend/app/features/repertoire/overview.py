"""Everything the repertoire page shows for one color."""

from collections import Counter
from datetime import date
from uuid import UUID

from psycopg import Connection

from ..openings import family_of, load_games, visits_to
from .games import gaps, left_at, slips, suggest
from .lines import Lines, after_move, load, san_of


def _openings(lines: Lines) -> list[dict]:
    """The openings the lines go through, each with where it starts and how many moves."""
    rows = {}
    for position, line in lines.mine.items():
        family = (name := lines.names[position]) and family_of(name)
        if family:
            row = rows.setdefault(family, {"name": family, "line": line, "moves": 0})
            row["moves"] += 1
    return list(rows.values())


def overview(
    conn: Connection,
    user_id: UUID,
    color: str,
    time_class: str | None = None,
    since: date | None = None,
) -> dict:
    """Everything the page needs for one color. `replies` has the answered moves of each of
    the opponent's positions, which the user's games may never have reached."""
    saved = load(conn, user_id)
    games = load_games(conn, user_id, color, time_class, since)
    visits = visits_to(games)
    lines = Lines(saved, color, Counter({at: len(found) for at, found in visits.items()}))
    left = Counter()
    if lines.mine:
        left.update((left_at(game["moves"], lines) or {"by": "stayed"})["by"] for game in games)
    return {
        "moves": len(lines.mine),
        "lines": sum(not lines.answers(position) for position in lines.theirs),
        "openings": _openings(lines),
        "aside": lines.aside,
        "replies": {
            position: [
                {"uci": uci, "san": san_of(position, uci), "answer": san_of(after, lines.saved[after])}
                for uci in lines.answers(position)
                if (after := after_move(position, uci))
            ]
            for position in lines.theirs
        },
        "games": {"total": len(games), **left} if lines.mine else None,
        "gaps": gaps(lines, visits),
        "slips": slips(lines, visits),
        "suggestions": suggest(visits, lines.saved, color),
    }
