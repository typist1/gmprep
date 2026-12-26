"""What to expect from a player, and where it meets the user's own openings.

`visits` are always the opponent's games by position, and `mine` the user's. A result is always
from the side of whoever's games they are.
"""

from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from math import comb, sqrt

import chess

from ..openings import BAD, eval_of, family_of, moves_from, name_of, roots, visits_to
from ..repertoire.games import split, usual_move
from ..repertoire.lines import START, after_move, is_mine
from .exploits import exploits, found_in, in_games, mistakes, tactics

ENOUGH = 3  # fewer of their games in a position can't say what comes next
LEAST_CHANCE = 0.03  # about 1 in 33 games
MARK_GAMES = 20  # before an opening's result may be called better or worse than expected
RECENT = 10  # the newest times in a position, compared with the ones before
CHANGE = 0.4  # how much more often a move has to come up lately
BY_LUCK = 0.005  # many positions are compared, so one alone has to be very unlikely

Visits = dict[str, list[tuple[dict, int]]]


@lru_cache(maxsize=4)
def _read(lines: tuple[str, ...]) -> list[list[dict]]:
    """The moves of each game with the positions before them. Games share the ones they have
    in common, so each is only worked out once."""
    first: dict = {}
    games = []
    for line in lines:
        moves, here, board = [], first, None
        for index, uci in enumerate(line.split()):
            if uci not in here:
                if board is None:
                    board = chess.Board()
                    for move in moves:
                        board.push_uci(move["uci"])
                move = chess.Move.from_uci(uci)
                here[uci] = (
                    {
                        "ply": index + 1,
                        "color": "black" if index % 2 else "white",
                        "position": board.epd(),
                        "san": board.san(move),
                        "uci": uci,
                    },
                    {},
                )
                board.push(move)
            step, here = here[uci]
            moves.append(step)
        games.append(moves)
    return games


def with_moves(games: list[dict]) -> list[dict]:
    read = _read(tuple(game["moves"] for game in games))
    return [{**game, "id": at, "moves": moves} for at, (game, moves) in enumerate(zip(games, read))]


def matching(games: list[dict], color: str, time_class: str | None, since: date | None) -> list[dict]:
    return [
        game
        for game in games
        if game["color"] == color
        and (time_class is None or game["time_class"] == time_class)
        and (since is None or game["played"][:10] >= since.isoformat())
    ]


def results(visits: list[tuple[dict, int]]) -> dict:
    outcomes = Counter(game["outcome"] for game, _ in visits)
    return {"games": len(visits), **{name: outcomes[name] for name in ("won", "lost", "draw")}}


def position(here: list[tuple[dict, int]], mine: list[tuple[dict, int]]) -> dict:
    """One position, with every move that they or the user met or played there."""
    theirs, own = split(here), {move["uci"]: move for move in moves_from(mine)}
    names = Counter(
        name[1]
        for game, at in here
        if (name := name_of([move["position"] for move in game["moves"][: at + 1]]))
    )
    sans = {game["moves"][at]["uci"]: game["moves"][at]["san"] for game, at in [*here, *mine]}
    return {
        "name": names.most_common(1)[0][0] if names else None,
        **results(here),
        "eval": eval_of(mine),
        "mine": results(mine),
        "moves": [
            {
                "uci": uci,
                "san": sans[uci],
                **results(theirs.get(uci, [])),
                "mine": own[uci]["games"] if uci in own else 0,
                "label": own[uci]["label"] if uci in own else None,
            }
            for uci in {**theirs, **own}
        ],
        "newest": [game["id"] for game, _ in here[:3]],
    }


# --- What to get ready ---


def usual_moves(mine: Visits, color: str) -> dict[str, str]:
    """The move the user plays most in each position, if nothing speaks against it."""
    return {
        at: move
        for at, here in mine.items()
        if is_mine(at, color) and (move := usual_move(here))
    }


def _bad_times(mine: list[tuple[dict, int]]) -> int:
    return sum(move["games"] for move in moves_from(mine) if move["label"] in BAD)


def to_prepare(
    visits: Visits, mine: Visits, saved: dict[str, str], usual: dict[str, str], color: str
) -> list[dict]:
    """Positions that are likely to come up where the user has no answer or keeps going wrong,
    most likely first. Saving a move there takes it off the list.

    Follows the user's answers and what the opponent replied to them. `chance` is how often that
    gets here, if the opponent goes on as before.
    """
    found: dict[str, dict] = {}
    todo = [(START, [], 1.0)]
    while todo:
        at, line, chance = todo.pop()
        here = visits.get(at, [])
        if len(here) < ENOUGH or chance < LEAST_CHANCE:
            continue
        if not is_mine(at, color):
            for uci, group in split(here).items():
                # One more, for the move they haven't shown yet.
                share = len(group) / (len(here) + 1)
                todo.append((after_move(at, uci), [*line, uci], chance * share))
            continue
        own, move = mine.get(at, []), saved.get(at) or usual.get(at)
        bad = _bad_times(own)
        if line and at not in saved and (move is None or bad >= 2):
            row = found.setdefault(
                at,
                {
                    "line": line,
                    "name": position(here, [])["name"],
                    "chance": 0.0,
                    "games": len(here),
                    "met": len(own),
                    "bad": bad,
                },
            )
            row["chance"] += chance
        if move:
            todo.append((after_move(at, move), [*line, move], chance))
    return sorted(found.values(), key=lambda row: -row["chance"])


def likely_line(visits: Visits, answers: dict[str, str], color: str) -> dict | None:
    """The user's answers against the reply that comes most often, while there are enough games."""
    at, line, games, end = START, [], 0, 0
    while len(here := visits.get(at, [])) >= ENOUGH:
        if is_mine(at, color):
            move = answers.get(at)
            if move is None:
                break
        else:
            move, group = next(iter(split(here).items()))
            if len(group) < ENOUGH:
                break
            games, end = len(group), len(line) + 1
        line.append(move)
        at = after_move(at, move)
    return {"line": line[:end], "games": games} if end else None


# --- What stands out ---


def _by_luck(times: int, before: int, recent: int, older: int) -> float:
    """How likely it is that at least this many of the times fall in the recent games, if when
    it was played made no difference."""
    total, played = recent + older, times + before
    ways = sum(
        comb(played, count) * comb(total - played, recent - count)
        for count in range(times, min(played, recent) + 1)
    )
    return ways / comb(total, recent)


def changes(visits: Visits, color: str) -> list[dict]:
    """Moves the opponent has started to play much more often. One game type at a time, or
    playing more blitz than before would look like a new opening."""
    rows = []
    for at, here in visits.items():
        if is_mine(at, color):
            continue
        kinds = defaultdict(list)
        for game, index in here:
            kinds[game["time_class"]].append((game, index))
        for kind, group in kinds.items():
            recent, older = group[:RECENT], group[RECENT:]
            if len(older) < RECENT:
                continue
            before = {uci: len(games) for uci, games in split(older).items()}
            for uci, games in split(recent).items():
                times, earlier = len(games), before.get(uci, 0)
                if (
                    times / RECENT - earlier / len(older) >= CHANGE
                    and _by_luck(times, earlier, RECENT, len(older)) < BY_LUCK
                ):
                    game, index = games[0]
                    rows.append(
                        {
                            "line": [move["uci"] for move in game["moves"][: index + 1]],
                            "time_class": kind,
                            "times": times,
                            "recent": RECENT,
                            "before": earlier,
                            "older": len(older),
                        }
                    )
    # Everything after a new move is new too, so only its first position says something.
    rows.sort(key=lambda row: len(row["line"]))
    first = []
    for row in rows:
        if not any(row["line"][: len(other["line"])] == other["line"] for other in first):
            first.append(row)
    return sorted(first, key=lambda row: -row["older"])


def _against_ratings(visits: list[tuple[dict, int]]) -> str | None:
    """Whether the results are clearly `better` or `worse` than both ratings suggest."""
    rated = [game for game, _ in visits if game["rating"] and game["rival_rating"]]
    if len(rated) < MARK_GAMES:
        return None
    points = {"won": 1, "draw": 0.5, "lost": 0}
    expected = [1 / (1 + 10 ** ((game["rival_rating"] - game["rating"]) / 400)) for game in rated]
    gap = sum(points[game["outcome"]] for game in rated) - sum(expected)
    if abs(gap) <= 2 * sqrt(sum(value * (1 - value) for value in expected)):
        return None
    return "better" if gap > 0 else "worse"


def openings(visits: Visits, found: dict) -> list[dict]:
    rows = []
    for name, at in roots(visits, family_of).items():
        here = visits[at]
        if len(here) >= ENOUGH:
            game, index = here[0]
            line = [move["uci"] for move in game["moves"][:index]]
            rows.append(
                {
                    "name": name,
                    "line": line,
                    **results(here),
                    **in_games([game for game, _ in here], found),
                    "stands_out": _against_ratings(here),
                }
            )
    return sorted(rows, key=lambda row: (-row["games"], row["name"]))


def on_time(games: list[dict]) -> list[dict]:
    """Lost games, and how many of them on time. Each game type on its own."""
    lost = defaultdict(list)
    for game in games:
        if game["outcome"] == "lost":
            lost[game["time_class"]].append(game["ended"] == "timeout")
    rows = [
        {"time_class": kind, "lost": len(times), "on_time": sum(times)}
        for kind, times in lost.items()
        if len(times) >= 10
    ]
    return sorted(rows, key=lambda row: -row["lost"])


def report(
    games: list[dict], own: list[dict], saved: dict[str, str], color: str,
    time_class: str | None = None, since: date | None = None,
) -> dict:
    """Everything the page needs when the user has `color`, so stepping never waits.

    `own` are the user's games with that color, of every type and time: the filters are about
    what the opponent plays, not about what the user knows.
    """
    other = "black" if color == "white" else "white"
    # Read all of them before filtering, so another filter doesn't read them again.
    theirs = matching(with_moves(games), other, time_class, since)
    both = [game for side in ("white", "black") for game in matching(games, side, time_class, since)]
    visits, mine = visits_to(theirs), visits_to(own)
    usual, found = usual_moves(mine, color), found_in(games)
    answers = {**usual, **saved}
    wrong, after_wrong = exploits(visits, found, answers, color)
    shown = {at: here for at, here in visits.items() if len(here) > 1 or at == START}
    positions = {at: position(here, mine.get(at, [])) for at, here in shown.items()}
    linked = {game for found in positions.values() for game in found["newest"]}
    return {
        "total": len(theirs),
        "time_classes": [kind for kind, _ in Counter(g["time_class"] for g in games).most_common()],
        "likely": likely_line(visits, answers, color),
        "prepare": to_prepare(visits, mine, saved, usual, color),
        "changes": changes(visits, color)[:3],
        "exploits": wrong,
        "after_mistake": after_wrong,
        "tactics": {
            **in_games(theirs, found),
            "kinds": tactics(theirs, found),
            "mistakes": mistakes(theirs, found),
        },
        "openings": openings(visits, found),
        "on_time": on_time(both),
        "positions": positions,
        "usual": usual,
        "games": {
            game["id"]: {name: game[name] for name in ("url", "outcome", "rival_rating", "time_class", "played")}
            for game in theirs
            if game["id"] in linked
        },
    }
