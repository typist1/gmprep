"""The user's games against their lines, and the lines they already play."""

from collections import defaultdict
from collections.abc import Iterator
from uuid import UUID

from psycopg import Connection

from ...errors import NotFound
from ..openings import MAX_PLY, family_of, moves_from, name_of
from .lines import FIRST_FIELDS, START, Lines, after_move, is_mine, is_over, load, san_of

# A move is only suggested if the user played it this often, and it costs less than this
# many pawns. See docs/features/repertoire.md for what other numbers gave.
SUGGEST_GAMES = 3
SUGGEST_COST = 0.5
LOW_SCORE = 0.35  # results this poor rule a move out, but only over enough games
LOW_SCORE_GAMES = 20

GAME = f"""
select ug.color as mine, m.color, m.ply, m.san, m.uci, {FIRST_FIELDS} as position
from public.user_games ug join public.moves m on m.game_id = ug.game_id
where ug.user_id = %s and ug.game_id = %s and m.ply <= {MAX_PLY}
order by m.ply
"""


def left_at(moves: list[dict], lines: Lines) -> dict | None:
    """Where a game left the lines, or None if it stayed as far as this looks.

    By `me`: played something else than the saved move. By `opponent`: a reply without an
    answer, where others have one. `end`: the line had no answers from there. An opponent
    who comes back into the lines by another move order never left them.
    """
    unanswered = None
    for index, move in enumerate(moves):
        if move["color"] == lines.color:
            saved = lines.saved[move["position"]] if move["position"] in lines.mine else None
            if saved and move["uci"] != saved:
                return {"by": "me", "ply": move["ply"], "san": move["san"]}
            continue
        last = index + 1 == len(moves)
        after = after_move(move["position"], move["uci"]) if last else moves[index + 1]["position"]
        if after in lines.mine or (last and is_over(after)):
            unanswered = None
        else:
            unanswered = unanswered or move
    if not unanswered:
        return None
    by = "opponent" if lines.answers(unanswered["position"]) else "end"
    return {"by": by, "ply": unanswered["ply"], "san": unanswered["san"]}


def split(visits: list[tuple[dict, int]]) -> dict[str, list[tuple[dict, int]]]:
    """The games that reached a position, by the move played there. Most common first."""
    played = defaultdict(list)
    for game, at in visits:
        played[game["moves"][at]["uci"]].append((game, at))
    return dict(sorted(played.items(), key=lambda row: -len(row[1])))


def _links(visits: list[tuple[dict, int]]) -> list[tuple[int, int, str]]:
    """Game ids, newest first, with the ply and name of the move played there."""
    return [(game["id"], at + 1, game["moves"][at]["san"]) for game, at in visits]


def gaps(lines: Lines, visits: dict) -> list[dict]:
    """Replies met in games that have no answer yet, most common first."""
    rows = []
    for position, line in lines.theirs.items():
        answers = lines.answers(position)
        for uci, group in split(visits.get(position, [])).items():
            if uci in answers or is_over(after_move(position, uci)):
                continue
            rows.append(
                {
                    "line": [*line, uci],
                    "name": lines.names[position],
                    "ends": not answers,
                    "games": len(group),
                    "visits": _links(group),
                }
            )
    return sorted(rows, key=lambda row: -row["games"])


def slips(lines: Lines, visits: dict) -> list[dict]:
    """Positions where the user played something else than the saved move, most often first."""
    rows = []
    for position, line in lines.mine.items():
        others = split(visits.get(position, []))
        others.pop(lines.saved[position], None)
        if not others:
            continue
        slips = [
            (game, at)
            for game, at in visits[position]
            if game["moves"][at]["uci"] != lines.saved[position]
        ]
        rows.append(
            {
                "line": line,
                "san": san_of(position, lines.saved[position]),
                "name": lines.names[position],
                "played": [
                    {"san": san_of(position, uci), "games": len(group)}
                    for uci, group in others.items()
                ],
                "games": len(slips),
                "visits": _links(slips),
            }
        )
    return sorted(rows, key=lambda row: -row["games"])


# --- A start from the user's own games ---


def usual_move(visits: list[tuple[dict, int]]) -> str | None:
    """The move played most here that nothing speaks against. None if there isn't one,
    or if no game with it is analyzed yet."""
    for move in moves_from(visits):
        score = (move["won"] + move["draw"] / 2) / move["games"]
        if (
            move["games"] >= SUGGEST_GAMES
            and move["label"] == "good"
            and move["cost"] < SUGGEST_COST
            and not (move["games"] >= LOW_SCORE_GAMES and score < LOW_SCORE)
        ):
            return move["uci"]
    return None


def _usual_lines(
    visits: dict, saved: dict[str, str], color: str
) -> Iterator[tuple[list[str], list[str]]]:
    """Lines through replies met SUGGEST_GAMES times, answered with the saved move or the
    usual one. Each comes with the positions along it."""
    todo, seen = [(START, [], [])], set()
    while todo:
        position, line, path = todo.pop()
        path = [*path, position]
        here, moves = visits.get(position, []), []
        if position not in seen:
            seen.add(position)
            if is_mine(position, color):
                move = saved.get(position) or usual_move(here)
                moves = [move] if move else []
            else:
                replies = split(here)
                moves = [uci for uci, games in replies.items() if len(games) >= SUGGEST_GAMES]
        if not moves:
            yield line, path
        todo += [(after_move(position, move), [*line, move], path) for move in reversed(moves)]


def suggest(visits: dict, saved: dict[str, str], color: str) -> list[dict]:
    """Lines the user already plays, by opening, that would add moves to the saved ones."""
    found: dict[tuple, list[str]] = {}
    for line, path in _usual_lines(visits, saved, color):
        new = [
            index
            for index, position in enumerate(path[: len(line)])
            if is_mine(position, color) and position not in saved
        ]
        if new:  # a line ends with the last move it adds
            found[tuple(line[: new[-1] + 1])] = path[: new[-1] + 2]
    shorter = {line[:size] for line in found for size in range(len(line))}
    openings = {}
    for line, path in found.items():
        if line in shorter:
            continue
        name = name_of(path)
        family = (family_of(name[1]) or name[1]) if name else "Other"
        moves = [at for at in path[:-1] if is_mine(at, color)]
        row = openings.setdefault(family, {"name": family, "lines": [], "new": set()})
        new = [position for position in moves if position not in saved]
        row["new"].update(new)
        last = path[-2]
        games = len(split(visits.get(last, [])).get(line[-1], []))
        row["lines"].append({"line": list(line), "new": len(new), "games": games})
    for row in openings.values():
        row["new"] = len(row["new"])
    return list(openings.values())


def where_left(conn: Connection, user_id: UUID, game_id: int) -> dict:
    """Where one game left the lines. `left` is null if it didn't, or there are no lines."""
    moves = conn.execute(GAME, (user_id, game_id)).fetchall()
    if not moves:
        raise NotFound("Game not found.")
    lines = Lines(load(conn, user_id), moves[0]["mine"])
    return {"moves": len(lines.mine), "left": left_at(moves, lines) if lines.mine else None}
