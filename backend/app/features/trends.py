"""Is it getting better? The user's games in groups of 100, oldest first, and their practice.

Only full groups count, so a result doesn't change with every new game. Only games with the
same time control are put together. Reasons and numbers: docs/features/trends.md.
"""

from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from math import sqrt
from statistics import median
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from psycopg import Connection

from ..config import current_user_id
from ..db import connect
from ..shared import Day, user_day
from ..store import OUTCOME
from .insights import MIN_GAMES, WINNING
from .training import PRACTICED_DAYS

router = APIRouter()

GROUP = 100  # games
SHOWN = 12  # groups, and weeks of practice
LEARNED = 3  # right answers in a row

# 99% instead of the 95% in Insights: three measures are tested, again with every new group.
CLEAR = 2.58
# How far each point's range reaches. Two ranges of the same size stop overlapping just
# when the difference between them is clear.
REACH = CLEAR / sqrt(2)

# Rated games only. Pasted ones are picked by hand, so they say nothing about the usual level.
GAMES = f"""
select g.id, g.source as site,
  lower(case ug.color when 'white' then g.white else g.black end) as name,
  g.time_class, g.base_time, g.increment, (g.date_played at time zone %(zone)s)::date as day,
  case ug.color when 'white' then g.white_rating else g.black_rating end as rating,
  {OUTCOME} as outcome, g.ended, g.status, g.first_depth, g.second_depth, g.stockfish_version
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %(user_id)s and g.source <> 'pgn' and g.rated
  and g.date_played is not null and g.time_class is not null
order by g.date_played, g.id
"""

# The same moves as in Insights: fully checked games, positions still in play.
CHECKED = """
select g.id, max(m.win_before) as best_win,
  count(*) filter (where m.win_before between 10 and 90)::int as moves,
  count(*) filter (where m.win_before between 10 and 90
    and m.label in ('mistake', 'blunder'))::int as bad
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
where ug.user_id = %(user_id)s and g.id = any(%(ids)s) and g.status = 'second'
  and m.label is not null and m.win_before is not null
group by g.id
"""

# How much was practiced each day. Asking for a hint or the answer saves no attempt.
AMOUNTS = {
    "Puzzles": """select (attempted_at at time zone %(zone)s)::date as day,
      count(distinct mistake_id) as count
      from public.attempts where user_id = %(user_id)s and line = '{}' group by 1""",
    "Opening moves": "select day, count(*) from public.drill_tries"
    " where user_id = %(user_id)s group by 1",
    "Played out": "select (played_at at time zone %(zone)s)::date as day, count(*)"
    " from public.playouts where user_id = %(user_id)s group by 1",
    "Quick decisions": "select (tried_at at time zone %(zone)s)::date as day, count(*)"
    " from public.clock_tries where user_id = %(user_id)s group by 1",
    "Safety checks": "select (tried_at at time zone %(zone)s)::date as day, count(*)"
    " from public.spot_tries where user_id = %(user_id)s group by 1",
    "Calculations": "select (tried_at at time zone %(zone)s)::date as day, count(*)"
    " from public.calculations where user_id = %(user_id)s group by 1",
    "Endgames": "select day, count(*) from public.endgame_tries"
    " where user_id = %(user_id)s group by 1",
}

ALL_AMOUNTS = " union all ".join(
    f"select '{name}' as name, amount.* from ({query}) as amount(day, count)"
    for name, query in AMOUNTS.items()
)

# For each game: how often it happened, out of how many times it could have.
Pairs = list[tuple[int, int]]


def spread(pairs: Pairs) -> tuple[float, float]:
    """The rate, and its standard error worked out from whole games, because moves from the
    same game are alike. Never below what plain chance gives, so 0 of 100 isn't certain."""
    hits, total = sum(hit for hit, _ in pairs), sum(of for _, of in pairs)
    rate, near = hits / total, (hits + 1) / (total + 2)
    by_game = sqrt(sum((hit - rate * of) ** 2 for hit, of in pairs)) / total
    return rate, max(by_game, sqrt(near * (1 - near) / total))


def change(first: Pairs, newest: Pairs) -> tuple[str, float]:
    """"up" or "down" if it's too big for luck, otherwise "same". Also how big a change
    has to be."""
    (before, error_before), (now, error_now) = spread(first), spread(newest)
    needed = CLEAR * sqrt(error_before**2 + error_now**2)
    state = "same" if abs(now - before) <= needed else "up" if now > before else "down"
    return state, needed


def _settings(game: dict) -> tuple:
    return game["first_depth"], game["second_depth"], game["stockfish_version"]


def comparable(groups: list[list[dict]]) -> list[list[dict]]:
    """Fully analyzed groups with the same Stockfish settings as the newest of them. Other
    settings find other mistakes, which would look like a change in how the user plays."""
    done = []
    for group in groups:
        settings = {_settings(game) for game in group if game["status"] == "second"}
        if len(settings) == 1 and all(game["status"] in ("second", "failed") for game in group):
            done.append((settings, group))
    return [group for settings, group in done if settings == done[-1][0]]


def left_out(groups: list[list[dict]], judged: list[list[dict]]) -> str | None:
    """Why some groups have no point in what depends on the analysis."""
    waiting = sum(game["status"] in ("pending", "first") for group in groups for game in group)
    if waiting:
        return f"{'1 game is' if waiting == 1 else f'{waiting} games are'} still being analyzed."
    if missing := len(groups) - len(judged):
        return (
            f"{'1 group is' if missing == 1 else f'{missing} groups are'} left out, because"
            " Stockfish checked those games with other settings."
        )
    return None


def measure(
    groups: list[list[dict]],
    pair: Callable[[dict], tuple[int, int] | None],
    words: dict[str, str],
    unit: str,
    gap: str | None = None,
    **about,
) -> dict:
    """`pair` gives what one game adds, or None if it doesn't count."""
    points, kept, notes = [], [], []
    for group in groups:
        pairs = [found for game in group if (found := pair(game)) and found[1]]
        if len(pairs) < MIN_GAMES:
            continue
        rate, error = spread(pairs)
        kept.append(pairs)
        points.append(
            {
                "from": group[0]["day"], "to": group[-1]["day"],
                "count": sum(hit for hit, _ in pairs), "of": sum(of for _, of in pairs),
                "rate": rate,
                "low": max(0, rate - REACH * error), "high": min(1, rate + REACH * error),
            }
        )
    headline = "Too early to compare"
    if len(points) > 1:
        # A third of the groups on each side: with more history, smaller changes show.
        size = max(1, len(kept) // 3)
        first, newest = sum(kept[:size], []), sum(kept[-size:], [])
        state, needed = change(first, newest)
        headline = words[state]
        which = ("group", "") if size == 1 else (f"{size} groups", f" {size}")
        notes.append(
            f"{_number(spread(newest)[0])} in 100 {unit} in the newest {which[0]},"
            f" {_number(spread(first)[0])} in the first{which[1]}. A difference under"
            f" {_number(needed)} could be luck."
        )
    elif points:
        notes.append(f"{_number(points[0]['rate'])} in 100 {unit} so far.")
    notes += [gap] if gap else []
    return about | {
        "headline": headline, "unit": unit, "note": " ".join(notes) or None, "points": points,
    }


def _number(rate: float) -> str:
    return f"{100 * rate:.1f}".removesuffix(".0")


def measures(groups: list[list[dict]], checked: dict[int, dict]) -> list[dict]:
    """The three that training is aimed at and that 100 games can say something about."""
    judged = comparable(groups)

    def bad_moves(game: dict) -> tuple[int, int] | None:
        return (row["bad"], row["moves"]) if (row := checked.get(game["id"])) else None

    def wins_kept(game: dict) -> tuple[int, int] | None:
        row = checked.get(game["id"])
        return (game["outcome"] == "won", 1) if row and row["best_win"] >= WINNING else None

    gap = left_out(groups, judged)
    return [
        measure(
            judged, bad_moves,
            {
                "up": "You play bad moves more often than you did",
                "down": "You play bad moves less often than you did",
                "same": "No clear change in how often you play a bad move",
            },
            "moves", gap, key="bad", title="Bad moves",
            about="Mistakes and blunders, in positions that were still in play.",
        ),
        measure(
            groups, lambda game: (game["outcome"] == "lost" and game["ended"] == "timeout", 1),
            {
                "up": "You lose on time more often than you did",
                "down": "You lose on time less often than you did",
                "same": "No clear change in how often you lose on time",
            },
            "games", key="time", title="Lost on time",
            about="Out of all your games, not only the lost ones.",
        ),
        measure(
            judged, wins_kept,
            {
                "up": "You win more of your winning games than you did",
                "down": "You win fewer of your winning games than you did",
                "same": "No clear change in how many winning games you win",
            },
            "winning games", gap, key="ahead", title="Winning games you won",
            about=f"Games where your winning chance reached {WINNING}% at some point.",
        ),
    ]


def rating(games: list[dict], groups: list[list[dict]]) -> dict | None:
    """The last rating of each day. It's shown as it is: nothing here can tell a better
    player from a good week."""
    rated = [game for game in games if game["rating"] is not None]
    if not rated:
        return None
    swings = [
        max(values) - min(values)
        for group in groups
        if (values := [game["rating"] for game in group if game["rating"] is not None])
    ]
    return {
        "days": [
            {"day": day, "rating": value}
            for day, value in {game["day"]: game["rating"] for game in rated}.items()
        ],
        "swing": round(median(swings)) if swings else None,
    }


def practice(conn: Connection, user_id: UUID, day: Day) -> dict:
    """How much, by week. No success rate: missed puzzles come back sooner, so it would
    fall for somebody who learns."""
    values = {"user_id": user_id, "zone": day.zone}
    days = [row["day"] for row in conn.execute(PRACTICED_DAYS, values)]
    monday = lambda at: at - timedelta(at.weekday())  # noqa: E731
    amounts = {name: Counter() for name in AMOUNTS}
    for row in conn.execute(ALL_AMOUNTS, values):
        amounts[row["name"]][monday(row["day"])] += row["count"]
    per_week = Counter(monday(at) for at in days)
    weeks = []
    if days:
        at = max(monday(min(days)), monday(day.today) - timedelta(7 * (SHOWN - 1)))
        while at <= day.today:
            counts = {name: found[at] for name, found in amounts.items()}
            weeks.append({"start": at, "days": per_week[at], "amounts": counts})
            at += timedelta(7)
    puzzles = conn.execute(
        "select count(*)::int as tried, count(*) filter (where streak >= %(learned)s)::int"
        " as learned from public.puzzle_progress where user_id = %(user_id)s",
        values | {"learned": LEARNED},
    ).fetchone()
    return {
        "days": len(days),
        "last_28": sum(0 <= (day.today - at).days < 28 for at in days),
        "first": min(days, default=None),
        "weeks": weeks,
        "puzzles": puzzles,
    }


def _kind(game: dict) -> str:
    """Different clocks and accounts are never mixed."""
    clock = "" if game["base_time"] is None else f"{game['base_time']}+{game['increment'] or 0}"
    return "/".join([game["site"], game["name"] or "", game["time_class"], clock])


def _label(game: dict, others: list[dict]) -> str:
    """"Blitz 3+2", with the site or the username when that isn't clear by itself."""
    label = game["time_class"].capitalize()
    if (base := game["base_time"]) is not None:
        label += f" {f'{base}s' if base < 60 else f'{base / 60:g}'}+{game['increment'] or 0}"
    if len({other["site"] for other in others}) > 1:
        label += f" on {game['site'].capitalize()}"
    if len({other["name"] for other in others if other["site"] == game["site"]}) > 1:
        label += f" as {game['name']}"
    return label


def build(conn: Connection, user_id: UUID, day: Day, kind: str | None = None) -> dict:
    """`kind` is the most played one if it's left out or unknown."""
    by_kind: dict[str, list[dict]] = {}
    for game in conn.execute(GAMES, {"user_id": user_id, "zone": day.zone}):
        by_kind.setdefault(_kind(game), []).append(game)
    ordered = sorted(by_kind, key=lambda key: -len(by_kind[key]))
    listed = [key for key in ordered if len(by_kind[key]) >= MIN_GAMES] or ordered[:1]
    samples = [by_kind[key][0] for key in listed]
    result = {
        "kinds": [
            {"key": key, "name": _label(by_kind[key][0], samples), "games": len(by_kind[key])}
            for key in listed
        ],
        "kind": None, "group": GROUP, "to_next": GROUP, "rating": None, "measures": [],
        "practice": practice(conn, user_id, day),
    }
    if not listed:
        return result
    chosen = kind if kind in listed else listed[0]
    games = by_kind[chosen]
    full = len(games) // GROUP
    start = max(0, full - SHOWN) * GROUP
    groups = [games[at : at + GROUP] for at in range(start, full * GROUP, GROUP)]
    ids = [game["id"] for group in groups for game in group]
    checked = conn.execute(CHECKED, {"user_id": user_id, "ids": ids}).fetchall() if ids else []
    return result | {
        "kind": chosen,
        "to_next": GROUP - len(games) % GROUP,
        "rating": rating(games[start:], groups),
        "measures": measures(groups, {row["id"]: row for row in checked}),
    }


@router.get("/api/trends")
def trends(day: Annotated[Day, Depends(user_day)], kind: str | None = None):
    with connect() as conn:
        return build(conn, current_user_id(), day, kind)
