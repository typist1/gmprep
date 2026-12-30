"""The user's own openings, move by move.

Games are grouped by position, not by move order, so different ways into the same
position count together. Everything covers the first MAX_PLY plies only.
"""

import re
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path
from statistics import mean
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from psycopg import Connection

from ..config import current_user_id
from ..db import connect
from ..kept import ByGame
from ..store import OUTCOME

router = APIRouter()

MAX_PLY = 30
NAMES = Path(__file__).with_name("opening_names.tsv")
Color = Literal["white", "black"]
TimeClass = Literal["bullet", "blitz", "rapid", "classical", "daily"]
GENERAL = {
    "King's Pawn Game", "Queen's Pawn Game", "King's Knight Opening", "Queen's Gambit",
    "Zukertort Opening", "Indian Defense",
}
BAD = ("inaccuracy", "mistake", "blunder")
WORSE = {"good": 0, "inaccuracy": 1, "mistake": 2, "blunder": 3}
VARIATION_GAMES = 5  # fewer than this says nothing yet
MATE_CP = 1000  # a forced mate counts as 10 pawns when averaging what a move costs

# The filters match PuzzleFilter's, so puzzle counts agree with what "Practice" opens.
MATCHES = """ug.user_id = %(user_id)s
  and (%(color)s::text is null or ug.color = %(color)s)
  and (%(time_class)s::text is null or g.time_class = %(time_class)s)
  and (%(since)s::date is null or g.date_played >= %(since)s::date)"""

GAMES = f"""
select g.id, ug.color, {OUTCOME} as outcome, g.time_class, g.date_played,
  case ug.color when 'white' then g.black else g.white end as opponent,
  g.status in ('first', 'second') as checked
from public.user_games ug join public.games g on g.id = ug.game_id
where {MATCHES}
order by g.date_played desc nulls last, g.id desc
"""

# Of all games, whatever the filters are, so another filter downloads nothing.
MOVES = f"""
select m.id, m.game_id, m.ply, m.color, m.san, m.uci,
  array_to_string((string_to_array(m.fen_before, ' '))[1:4], ' ') as position,
  m.cp_before, m.mate_before, m.win_before, m.cp_after, m.mate_after, m.best_move, m.label,
  case when mi.is_puzzle then mi.id end as puzzle, mi.top_moves -> 0 as better
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id
left join public.mistakes mi on mi.move_id = m.id and m.color = ug.color
where ug.user_id = %(user_id)s and ug.game_id = any(%(games)s) and m.ply <= {MAX_PLY}
order by m.game_id, m.ply
"""
_moves = ByGame(MOVES, lambda row: row)

# Changes with every answer, so it's never kept.
RESTING = """
select mistake_id from public.puzzle_progress
where user_id = %(user_id)s and next_due > coalesce(%(today)s::date, current_date)
"""

LIBRARY = """
select count(*)::int as all_games,
  coalesce(array_agg(distinct g.time_class) filter (where g.time_class is not null), '{}')
    as time_classes
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %s
"""


@lru_cache(maxsize=1)
def _names() -> dict[str, tuple[str, str]]:
    names = {}
    for line in NAMES.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            position, code, name = line.split("\t")
            names[position] = (code, name)
    return names


def name_of(positions: list[str]) -> tuple[str, str] | None:
    """Code and name of the last named position, given each one's first four FEN fields."""
    names = _names()
    return next((names[p] for p in reversed(positions) if p in names), None)


def family_of(name: str) -> str | None:
    """'Sicilian Defense: Najdorf Variation, English Attack' -> 'Sicilian Defense'.

    None for names that only describe the first move or two. Their variations, like
    the London System, count as openings of their own."""
    family = re.split("[:,]", name)[0]
    if family not in GENERAL:
        return family
    return variation_of(name) if ":" in name else None


def variation_of(name: str) -> str:
    """'Sicilian Defense: Najdorf Variation, English Attack' -> without the last part"""
    return name.split(",")[0]


def load_games(
    conn: Connection,
    user_id: UUID,
    color: str | None = None,
    time_class: str | None = None,
    since: date | None = None,
    today: date | None = None,
) -> list[dict]:
    """The matching games, newest first, each with its first moves. `ready_puzzle` says if a
    move is a puzzle that is due or new."""
    values = {
        "user_id": user_id, "color": color, "time_class": time_class, "since": since, "today": today,
    }
    games = conn.execute(GAMES, values).fetchall()
    resting = {row["mistake_id"] for row in conn.execute(RESTING, values)}
    matching, moves = {game["id"] for game in games}, defaultdict(list)
    for move in _moves.load(conn, user_id).values():
        if move["game_id"] in matching:
            ready = move["puzzle"] is not None and move["puzzle"] not in resting
            moves[move["game_id"]].append({**move, "ready_puzzle": ready})
    for game in games:
        game["moves"] = moves[game["id"]]
    return games


def visits_to(games: list[dict]) -> dict[str, list[tuple[dict, int]]]:
    """Which games reached each position, and after how many plies. A game counts once."""
    visits = defaultdict(list)
    for game in games:
        seen = set()
        for index, move in enumerate(game["moves"]):
            if move["position"] not in seen:
                seen.add(move["position"])
                visits[move["position"]].append((game, index))
    return visits


def _record(visits: list[tuple[dict, int]]) -> dict:
    """How the games went from here, and how many had a mistake or blunder of the
    user's from this position on. Only checked games can have one."""
    outcomes = Counter(game["outcome"] for game, _ in visits)
    return {
        "games": len(visits),
        "won": outcomes["won"],
        "lost": outcomes["lost"],
        "draw": outcomes["draw"],
        "checked": sum(game["checked"] for game, _ in visits),
        "games_with_mistake": sum(
            any(move["ply"] > at for move in _mistakes(game)) for game, at in visits
        ),
    }


def _mistakes(game: dict) -> list[dict]:
    """The user's own mistakes and blunders, once the game is checked."""
    return [
        move
        for move in game["moves"]
        if game["checked"]
        and move["color"] == game["color"]
        and move["label"] in ("mistake", "blunder")
    ]


def _puzzles(visits: list[tuple[dict, int]]) -> int:
    """The ones that are due or new, which is what the practice button opens."""
    return sum(move["ready_puzzle"] for game, at in visits for move in game["moves"][at:])


def _line_to(visits: list[tuple[dict, int]]) -> list[str]:
    """The most common way to get here."""
    lines = Counter(tuple(move["uci"] for move in game["moves"][:at]) for game, at in visits)
    return list(lines.most_common(1)[0][0])


def _judge(played: list[dict]) -> tuple[str | None, float | None]:
    """The label of one move in one position, and what it costs in pawns.

    Stockfish nearly always says the same, so one checked game is enough to judge the
    others. Where games disagree, pass 2's deeper look wins, then what most of them say,
    then the milder label. Playing Stockfish's favorite costs nothing: a difference
    there is only noise.
    """
    checked = [move for move in played if move["label"]]
    checked = [move for move in checked if move["better"]] or checked
    if not checked:
        return None, None
    if any(move["uci"] == move["best_move"] for move in checked):
        return "good", 0.0
    labels = Counter(move["label"] for move in checked)
    label = max(labels, key=lambda name: (labels[name], -WORSE[name]))
    return label, round(max(0.0, mean(_cost(move) for move in checked)), 2)


def _cost(move: dict) -> float:
    def value(cp: int | None, mate: int | None) -> int:
        if mate is None:
            return max(-MATE_CP, min(MATE_CP, cp or 0))
        if mate == 0:  # this move was checkmate
            return MATE_CP if move["color"] == "white" else -MATE_CP
        return MATE_CP if mate > 0 else -MATE_CP

    before = value(move["cp_before"], move["mate_before"])
    after = value(move["cp_after"], move["mate_after"])
    return (before - after) / 100 * (1 if move["color"] == "white" else -1)


def moves_from(visits: list[tuple[dict, int]]) -> list[dict]:
    """What was played here, most common first."""
    played = defaultdict(list)
    for game, at in visits:
        played[game["moves"][at]["uci"]].append((game, at))
    rows = []
    for uci, group in played.items():
        moves = [game["moves"][at] for game, at in group]
        label, cost = _judge(moves)
        judged = {"uci": uci, "san": moves[0]["san"], "label": label, "cost": cost}
        rows.append({**judged, **_record(group), "newest": group[0][0]["id"]})
    return sorted(rows, key=lambda row: -row["games"])


def _known(visits: list[tuple[dict, int]]) -> dict | None:
    """A move played here after Stockfish looked at the position."""
    here = (game["moves"][at] for game, at in visits)
    return next((move for move in here if move["win_before"] is not None), None)


def eval_of(visits: list[tuple[dict, int]]) -> dict | None:
    """What Stockfish said about the position, from White's side like on every board."""
    known = _known(visits)
    if known is None:
        return None
    win = known["win_before"]
    win = win if known["color"] == "white" else 100 - win
    return {"cp": known["cp_before"], "mate": known["mate_before"], "win": win}


def _position(visits: list[tuple[dict, int]]) -> dict:
    here = [game["moves"][at] for game, at in visits]
    known = _known(visits)
    better = next((m["better"] for m in here if m["better"]), None)
    if better is None and known and known["best_move"]:
        better = {
            "line": [known["best_move"]],
            "cp": known["cp_before"],
            "mate": known["mate_before"],
        }
    names = Counter(
        name[1]
        for game, at in visits
        if (name := name_of([move["position"] for move in game["moves"][: at + 1]]))
    )
    return {
        "name": names.most_common(1)[0][0] if names else None,
        **_record(visits),
        "puzzles": _puzzles(visits),
        "eval": eval_of(visits),
        "better": better and {name: better[name] for name in ("line", "cp", "mate")},
        "moves": moves_from(visits),
        # Game ids, newest first, and how many plies each took to get here.
        "visits": [(game["id"], at) for game, at in visits],
    }


def roots(visits: dict[str, list[tuple[dict, int]]], named) -> dict[str, str]:
    """The position that stands for each opening: the one most games went through, and
    the earliest of those. `named` shortens the full names, or gives None to skip one."""
    best = {}
    for position, (_, full_name) in _names().items():
        if position in visits and (name := named(full_name)):
            score = (len(visits[position]), -min(at for _, at in visits[position]))
            if name not in best or score > best[name][0]:
                best[name] = (score, position)
    return {name: position for name, (_, position) in best.items()}


def _opening(name: str, visits: list[tuple[dict, int]]) -> dict:
    """Counts every game that went through the opening's position, so it agrees with
    the explorer and the puzzles behind its link."""
    return {
        "color": visits[0][0]["color"],
        "name": name,
        **_record(visits),
        "puzzles": _puzzles(visits),
        "line": _line_to(visits),
    }


def _most_games(row: dict) -> tuple:
    return -row["games"], row["name"], row["color"]


def _with_variations(visits: dict[str, list[tuple[dict, int]]]) -> list[dict]:
    """The openings, each with the variations common enough to compare."""
    families = roots(visits, family_of)
    variations = roots(visits, variation_of)
    rows = []
    for family, root in families.items():
        row = _opening(family, visits[root])
        inside = [
            _opening(name, visits[position])
            for name, position in variations.items()
            if name.startswith(f"{family}:")
            and VARIATION_GAMES <= len(visits[position]) < 0.9 * row["games"]
        ]
        rows.append({**row, "variations": sorted(inside, key=_most_games)})
    return sorted(rows, key=_most_games)


def summary(
    conn: Connection, user_id: UUID, time_class: str | None = None, since: date | None = None
) -> list[dict]:
    """The user's openings, most games first. Each one links to
    #/openings/{color}/{line joined by -}, which shows the same numbers."""
    games = load_games(conn, user_id, None, time_class, since)
    rows = []
    for color in ("white", "black"):
        mine = [game for game in games if game["color"] == color]
        visits = visits_to(mine)
        rows += [_opening(name, visits[at]) for name, at in roots(visits, family_of).items()]
    return sorted(rows, key=_most_games)


def _repeats(positions: dict[str, dict], visits: dict[str, list], color: str) -> list[dict]:
    """Positions where the user played a bad move in 2 or more games, most often first.

    Games that aren't checked yet count too, if the same move was judged in another."""
    found = []
    for key, position in positions.items():
        if (key.split()[1] == "w") != (color == "white"):
            continue
        bad = [move for move in position["moves"] if move["label"] in BAD]
        times = sum(move["games"] for move in bad)
        if times >= 2:
            found.append(
                {
                    "name": position["name"],
                    "line": _line_to(visits[key]),
                    "times": times,
                    "games": position["games"],
                    "moves": [
                        {name: move[name] for name in ("san", "label", "games", "cost")}
                        for move in bad
                    ],
                }
            )
    return sorted(found, key=lambda row: (-row["times"], -max(m["cost"] for m in row["moves"])))


def explore(
    conn: Connection,
    user_id: UUID,
    color: str,
    time_class: str | None = None,
    since: date | None = None,
    today: date | None = None,
) -> dict:
    """Everything the page needs, so stepping through moves never waits for the server.

    `positions` has the ones 2 or more games reached, by their first four FEN fields.
    """
    games = load_games(conn, user_id, color, time_class, since, today)
    visits = visits_to(games)
    positions = {key: _position(found) for key, found in visits.items() if len(found) > 1}
    if len(games) == 1:  # so a single game still shows its first move
        start = games[0]["moves"][0]["position"]
        positions[start] = _position(visits[start])
    library = conn.execute(LIBRARY, (user_id,)).fetchone()
    fields = ("opponent", "outcome", "time_class", "date_played", "checked")
    return {
        **library,
        "total": len(games),
        "openings": _with_variations(visits),
        "repeats": _repeats(positions, visits, color),
        "positions": positions,
        "games": {
            game["id"]: {name: game[name] for name in fields}
            | {
                "mistakes": [
                    {name: move[name] for name in ("ply", "san", "label")}
                    for move in _mistakes(game)
                ]
            }
            for game in games
        },
    }


@router.get("/api/openings")
def openings(
    color: Color,
    time_class: TimeClass | None = None,
    since: date | None = None,
    today: date | None = None,
):
    with connect() as conn:
        return explore(conn, current_user_id(), color, time_class, since, today)
