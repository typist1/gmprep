"""Where the user keeps going wrong. Counts only, worked out when the page is opened.

A headline only claims a difference that passes `compare`. Nothing here says why
something happens, because the counts can't show that.
"""

from collections import Counter
from collections.abc import Callable
from datetime import date
from math import exp, log, sqrt
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from psycopg import Connection

from ..analysis import clarity, motifs
from ..config import current_user_id
from ..db import connect
from ..kept import Newest
from ..store import OUTCOME
from . import openings
from .puzzles import MINE, PRACTICE, PRACTICE_IDS, TIME_LEFT, PuzzleFilter

router = APIRouter()

# What a group of moves needs before the page says anything about it.
MIN_MOVES = 100
MIN_GAMES = 20
MIN_BAD = 10

# Seconds that split the bars. The third clock limit and the second thinking limit are
# the "low-time" and "long-think" ones in puzzles.PRACTICE.
CLOCK_STEPS = {
    "bullet": (5, 10, 20, 40),
    "blitz": (10, 30, 60, 120),
    "rapid": (30, 60, 120, 300),
    "classical": (60, 120, 300, 900),
}
THINK_STEPS = {"bullet": (1, 3), "blitz": (3, 8), "rapid": (5, 20), "classical": (15, 60)}

PACE_MOVE = 20  # where the two clocks are compared
WINNING = 80  # win % that counts as having had a won game, and 20 as a lost one
LOSING = 25  # the same as "losing" in review/words.ts

# Which moves each bar covers, as conditions on the `mine` rows below.
LATER = "phase <> 'opening'"
GROUPS = {
    "low": "phase = 'middlegame' and time_left < %(c2)s",
    "enough": "phase = 'middlegame' and time_left >= %(c2)s",
    "left0": "phase = 'middlegame' and time_left < %(c0)s",
    "left1": "phase = 'middlegame' and time_left >= %(c0)s and time_left < %(c1)s",
    "left2": "phase = 'middlegame' and time_left >= %(c1)s and time_left < %(c2)s",
    "left3": "phase = 'middlegame' and time_left >= %(c2)s and time_left < %(c3)s",
    "left4": "phase = 'middlegame' and time_left >= %(c3)s",
    "chance": f"{LATER} and chance",
    "no_chance": f"{LATER} and not chance",
    "ahead": f"{LATER} and ahead",
    "even": f"{LATER} and win >= 30 and not ahead",
    "opening": "phase = 'opening'",
    "middlegame": "phase = 'middlegame'",
    "endgame": "phase = 'endgame'",
}
for _name, _clock in (("enough", "time_left >= %(c2)s"), ("low", "time_left < %(c2)s")):
    GROUPS |= {
        f"{_name}_quick": f"{LATER} and {_clock} and spent < %(t0)s",
        f"{_name}_medium": f"{LATER} and {_clock} and spent >= %(t0)s and spent < %(t1)s",
        f"{_name}_long": f"{LATER} and {_clock} and spent >= %(t1)s",
    }

FROM_GAMES = """
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %(user_id)s
"""

# Only fully checked games, so every label was found at the same depth. Positions that
# were already decided are left out, since hardly any move there can be called bad.
MOVES = f"""
with mine as materialized (
  select g.id as game_id, {OUTCOME} as outcome, m.label, m.phase, m.win_before as win,
    m.time_spent as spent, {TIME_LEFT} as time_left,
    {PRACTICE["chances"]} as chance, {PRACTICE["ahead"]} as ahead
  from public.user_games ug
  join public.games g on g.id = ug.game_id
  join public.moves m on m.game_id = g.id and m.color = ug.color
  where ug.user_id = %(user_id)s and g.status = 'second' and m.label is not null
    and m.win_before is not null {{where}}
)
select min(outcome) as outcome, max(win) as best_win, min(win) as worst_win, {", ".join(
    f"count(*) filter (where {group})::int as {name}_moves,"
    f" count(*) filter (where label in ('mistake', 'blunder') and {group})::int as {name}_bad,"
    f" count(*) filter (where label = 'blunder' and {group})::int as {name}_blunders"
    for name, group in ((name, f"win between 10 and 90 and {group}")
                        for name, group in GROUPS.items()))}
from mine group by game_id
"""

# Both clocks after the same move number, from games where both are known.
PACE = """
select (m.ply + 1) / 2 as move, count(*)::int as games,
  percentile_cont(0.5) within group (order by m.clock_seconds) as you,
  percentile_cont(0.5) within group (order by t.clock_seconds) as them,
  count(*) filter (where m.clock_seconds < t.clock_seconds)::int as behind,
  count(*) filter (where m.clock_seconds > t.clock_seconds)::int as in_front
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
join public.moves t on t.game_id = g.id
  and t.ply = m.ply + case ug.color when 'white' then 1 else -1 end
where ug.user_id = %(user_id)s and g.status = 'second'
  and m.clock_seconds is not null and t.clock_seconds is not null {where}
group by move having count(*) >= %(min_games)s order by move
"""

# How the user stood after the last move of the games they lost on time.
LOST_ON_TIME = f"""
select count(*)::int as games, count(*) filter (
    where case when m.color = ug.color then m.win_after else 100 - m.win_after end <= {LOSING}
  )::int as losing
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.ply = g.ply_count
where ug.user_id = %(user_id)s and g.status = 'second' and g.ended = 'timeout'
  and {OUTCOME} = 'lost' and m.win_after is not null {{where}}
"""


def compare(games: list[dict], a: str, b: str) -> dict:
    """How much more often moves in group `a` are bad than in group `b`.

    `state` is "more" or "less" only if the whole 95% range is on that side of 1,
    "same" if it isn't, and "few" without enough data. The range is worked out from
    whole games, because moves from the same game are alike. `extra` is how many bad
    moves `a` has beyond what `b`'s rate would give.
    """
    size = {}
    for group in (a, b):
        moves = sum(game[f"{group}_moves"] for game in games)
        bad = sum(game[f"{group}_bad"] for game in games)
        played = sum(game[f"{group}_moves"] > 0 for game in games)
        if moves < MIN_MOVES or played < MIN_GAMES or bad < MIN_BAD:
            return {"state": "few", "ratio": None, "low": None, "high": None, "extra": 0}
        size[group] = moves, bad
    (moves_a, bad_a), (moves_b, bad_b) = size[a], size[b]
    rate_a, rate_b = bad_a / moves_a, bad_b / moves_b
    spread = sqrt(
        sum(
            (
                (game[f"{a}_bad"] - rate_a * game[f"{a}_moves"]) / bad_a
                - (game[f"{b}_bad"] - rate_b * game[f"{b}_moves"]) / bad_b
            )
            ** 2
            for game in games
        )
    )
    middle = log(rate_a / rate_b)
    low, high = exp(middle - 1.96 * spread), exp(middle + 1.96 * spread)
    return {
        "state": "more" if low > 1 else "less" if high < 1 else "same",
        "ratio": rate_a / rate_b,
        "low": low,
        "high": high,
        "extra": bad_a - rate_b * moves_a,
    }


def compare_pace(pace: list[dict]) -> str:
    """Whether the user clearly tends to have less time than the opponent by PACE_MOVE."""
    at = next((point for point in pace if point["move"] == PACE_MOVE), None)
    if at is None or at["behind"] + at["in_front"] < MIN_GAMES:
        return "few"
    decided = at["behind"] + at["in_front"]
    share, margin = at["behind"] / decided, 1.96 * sqrt(0.25 / decided)
    return "less" if share - margin > 0.5 else "more" if share + margin < 0.5 else "same"


def duration(seconds: int) -> str:
    return f"{seconds} s" if seconds < 60 else f"{seconds // 60} min"


def spoken(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} seconds"
    return "a minute" if seconds == 60 else f"{seconds // 60} minutes"


def spans(steps: tuple[int, ...]) -> list[str]:
    """(10, 60) becomes "Under 10 s", "10 s to 1 min" and "1 min or more"."""
    names = [duration(step) for step in steps]
    between = [f"{start} to {end}" for start, end in zip(names, names[1:])]
    return [f"Under {names[0]}", *between, f"{names[-1]} or more"]


def how_often(rate: float) -> str:
    if rate >= 0.95:
        return "nearly every time"
    if rate >= 0.15:
        return f"about {round(rate * 10)} times in 10"
    return f"about 1 time in {round(1 / rate)}"


FEW = "Not enough games to say yet"


def _section(key: str, title: str, headline: str, about: str, **extra) -> dict:
    return {
        "key": key, "title": title, "headline": headline, "about": about, "note": None,
        "groups": [], "pace": [], "split": [], "openings": [], "tactics": [], "practice": [],
        "lead": False, "extra": 0,
    } | extra


def _bars(games: list[dict]) -> Callable[..., dict]:
    def bar(group: str, name: str, main: bool = False) -> dict:
        return {
            "name": name,
            "main": main,
            "enough": sum(game[f"{group}_moves"] for game in games) >= MIN_MOVES,
            "games": sum(game[f"{group}_moves"] > 0 for game in games),
        } | {
            what: sum(game[f"{group}_{what}"] for game in games)
            for what in ("moves", "bad", "blunders")
        }

    return bar


def time_section(
    games: list[dict], pace: list[dict], flagged: dict, time_class: str
) -> dict:
    steps = CLOCK_STEPS[time_class]
    slips, clock = compare(games, "low", "enough"), compare_pace(pace)
    slow = slips["state"] == "more"
    if clock == "less" and slow:
        headline = "You run low on time before your opponents, and you slip more once you do"
    elif slow:
        headline = "You slip more often when you're low on time"
    elif clock == "less":
        headline = "You use your time faster than your opponents"
    elif slips["state"] == "less":
        headline = "You slip less often when you're low on time"
    elif clock == "more":
        headline = "You keep more time on the clock than your opponents"
    elif slips["state"] == clock == "few":
        headline = FEW
    else:
        headline = "No clear pattern with your clock yet"
    bar = _bars(games)
    return _section(
        "low-time", "Time trouble", headline,
        f"Low on time means under {spoken(steps[2])} in {time_class}."
        " The bars cover middlegame moves only.",
        note=f"You lost {flagged['games']} games on time. In {flagged['losing']} of them you"
        " were already losing." if flagged["games"] >= MIN_BAD else None,
        pace=pace,
        groups=[{
            "title": "How often you play a bad move, by time left",
            "bars": [bar(f"left{i}", name, i < 3) for i, name in enumerate(spans(steps))],
        }],
        practice=["low-time"],
        extra=slips["extra"] if slow else 0,
    )


def chances_section(games: list[dict]) -> dict:
    found, bar = compare(games, "chance", "no_chance"), _bars(games)
    after = bar("chance", "After their bad move", True)
    headline = {
        "few": FEW,
        "same": "No clear difference after your opponent's bad moves yet",
        "less": "You play your best right after your opponent's bad moves",
    }.get(found["state"]) or (
        "When your opponent slips, you answer with a bad move "
        + how_often(after["bad"] / after["moves"])
    )
    return _section(
        "chances", "Missed chances", headline,
        "Covers middlegame and endgame moves. The opening is left out.",
        groups=[{
            "title": "How often you play a bad move",
            "bars": [after, bar("no_chance", "All other moves")],
        }],
        practice=["chances"],
        extra=found["extra"] if found["state"] == "more" else 0,
    )


def ahead_section(games: list[dict]) -> dict:
    reached = Counter(game["outcome"] for game in games if game["best_win"] >= WINNING)
    count, found, bar = reached.total(), compare(games, "ahead", "even"), _bars(games)
    return _section(
        "ahead", "Holding a lead",
        FEW if count < MIN_GAMES
        else f"You won {reached['won']} of the {count} games where you were clearly winning",
        "The bars cover middlegame and endgame moves.",
        note={
            "more": "You play bad moves more often when you're clearly better than when it's"
            " about even.",
            "less": "You play bad moves less often when you're clearly better than when it's"
            " about even.",
            "same": "No clear difference yet between having a lead and being about even.",
        }.get(found["state"]),
        split=[
            {"name": name, "count": reached[outcome]}
            for name, outcome in (("Won", "won"), ("Draw", "draw"), ("Lost", "lost"))
        ] if count >= MIN_GAMES else [],
        groups=[{
            "title": "How often you play a bad move",
            "bars": [bar("ahead", "Clearly better", True), bar("even", "About even")],
        }],
        practice=["ahead"],
        extra=found["extra"] if found["state"] == "more" else 0,
    )


def behind_section(games: list[dict]) -> dict:
    """No rates: from 20% there are only 20 points left to lose, so bad moves would look
    rarer than in even positions whatever the user plays."""
    reached = Counter(game["outcome"] for game in games if game["worst_win"] <= 100 - WINNING)
    count = reached.total()
    return _section(
        "behind", "Defending",
        FEW if count < MIN_GAMES
        else f"You saved {count - reached['lost']} of the {count} games where you were clearly"
        " losing",
        "Counts games where you were clearly losing on one of your turns. Wins on time count as"
        " saved. The puzzles are your mistakes in positions that were worse but not lost.",
        split=[
            {"name": name, "count": reached[outcome]}
            for name, outcome in (("Won", "won"), ("Draw", "draw"), ("Lost", "lost"))
        ] if count >= MIN_GAMES else [],
        practice=["behind"],
    )


def think_section(games: list[dict], time_class: str) -> dict:
    limit = spoken(CLOCK_STEPS[time_class][2])
    states = {
        f"with {limit} or more left": compare(games, "enough_long", "enough_quick")["state"],
        f"with under {limit} left": compare(games, "low_long", "low_quick")["state"],
    }
    words = {
        "more": "Your longer thinks go wrong more often than your quick moves",
        "less": "Your quick moves go wrong more often than your longer thinks",
    }
    clear = {when: state for when, state in states.items() if state in words}
    kinds = set(clear.values())
    if len(kinds) == 1:
        headline = words[kinds.pop()]
        if len(clear) == 1:
            headline += ", " + next(iter(clear))
    elif kinds:
        headline = "Whether you slip on long thinks or quick moves depends on your clock"
    elif set(states.values()) == {"few"}:
        headline = FEW
    else:
        headline = "No clear difference between quick moves and long thinks yet"
    bar, names = _bars(games), spans(THINK_STEPS[time_class])
    return _section(
        "long-think", "Time spent on a move", headline,
        "Covers middlegame and endgame moves.",
        note="People think longest in hard positions, so a long think isn't the cause by"
        " itself.",
        groups=[
            {
                "title": title,
                "bars": [
                    bar(f"{clock}_{think}", name, think == "long")
                    for think, name in zip(("quick", "medium", "long"), names)
                ],
            }
            for clock, title in (
                ("enough", f"With {limit} or more left"), ("low", f"With under {limit} left")
            )
        ],
        practice=["long-think"],
    )


PHASES = ("opening", "middlegame", "endgame")


def phase_section(games: list[dict]) -> dict:
    against = {
        phase: {compare(games, phase, other)["state"] for other in PHASES if other != phase}
        for phase in PHASES
    }
    most = next((phase for phase in PHASES if against[phase] == {"more"}), None)
    least = next((phase for phase in PHASES if against[phase] == {"less"}), None)
    if most:
        headline = f"You slip most often in the {most}"
    elif least:
        headline = f"You slip least often in the {least}"
    elif set().union(*against.values()) == {"few"}:
        headline = FEW
    else:
        headline = "No clear difference between the phases yet"
    bar = _bars(games)
    return _section(
        "phase", "By phase", headline, "Covers all your moves in positions still in play.",
        groups=[{
            "title": "How often you play a bad move",
            "bars": [bar(phase, phase.capitalize(), phase == (most or least)) for phase in PHASES],
        }],
        practice=list(PHASES),
    )


def clarity_section(kinds: Counter) -> dict:
    total = kinds.total()
    return _section(
        "clarity", "Obvious or subtle",
        f"Your {total} puzzle{'' if total == 1 else 's'}: {kinds['obvious']} obvious,"
        f" {kinds['subtle']} subtle, {kinds[None]} neither" if total else "No puzzles here yet",
        "An obvious mistake costs something clear that a quick look would catch. A subtle one"
        " only shows up several moves deep. The rest are neither.",
        split=[
            {"name": "Obvious", "count": kinds["obvious"]},
            {"name": "Neither", "count": kinds[None]},
            {"name": "Subtle", "count": kinds["subtle"]},
        ] if total else [],
        practice=["obvious", "subtle"],
    )


TACTICS = {
    "hanging": "Free pieces",
    "fork": "Forks",
    "pin": "Pins and skewers",
    "discovered": "Discovered attacks",
    "defender": "Removing the defender",
    "trapped": "Trapped pieces",
    "mate": "Mates in 3 or less",
    "promotion": "Promotions",
}
MIN_CHANCES = 20  # before saying how many were found


def tactics_section(
    puzzles: list[int], tactics: dict[int, dict], found: dict[str, dict]
) -> dict:
    """Plain counts. Some kinds are just more common than others, so they aren't compared."""
    missed, allowed = (
        Counter(
            motifs.FAMILY[tactics[id][side]["kind"]]
            for id in puzzles
            if id in tactics and tactics[id][side]
        )
        for side in ("missed", "allowed")
    )
    tagged = sum(id in tactics and any(tactics[id].values()) for id in puzzles)
    total, free, mate = len(puzzles), found["free"], found["mate"]
    notes = []
    if free["chances"] >= MIN_CHANCES:
        notes.append(
            f"When you could simply take a piece, you took it or played something as good"
            f" {free['found']} of {free['chances']} times."
        )
    if mate["chances"] >= MIN_CHANCES:
        notes.append(
            f"When you had mate in {motifs.QUICK_MATE} or less, you kept a forced mate"
            f" {mate['found']} of {mate['chances']} times."
        )
    return _section(
        "tactics", "Tactics",
        f"{tagged} of your {total} puzzle{'' if total == 1 else 's'}"
        f" {'is' if tagged == 1 else 'are'} about a tactic you missed or allowed"
        if tagged else "No tactics found in your puzzles yet",
        "Only counts tactics that clearly win a piece or mate within three moves. The other"
        " puzzles cost less or have no simple name. Some kinds come up more in everyone's games, so a high"
        " count isn't a weakness by itself.",
        note=" ".join(notes) or None,
        tactics=sorted(
            (
                {"name": name, "missed": missed[family], "allowed": allowed[family]}
                | {"practice": family}
                for family, name in TACTICS.items()
                if missed[family] or allowed[family]
            ),
            key=lambda row: -row["missed"] - row["allowed"],
        ),
    )


def openings_section(rows: list[dict]) -> dict:
    return _section(
        "openings", "Your openings", "The openings you play most",
        "A few games can't show which opening suits you, so this only counts them.",
        openings=rows[:5],
    )


def practice_counts(
    conn: Connection,
    user_id: UUID,
    only: PuzzleFilter,
    today: date,
    known: dict[str, list[int]] | None = None,
) -> dict[str, dict]:
    """For each named set: how many puzzles it has, and how many are due or new today.
    The same conditions as the puzzle page, so the numbers agree. `known` has the ids of
    sets that were already looked up."""
    where, values = only.where(conn, user_id)
    sets = dict(PRACTICE)
    for index, (name, find) in enumerate(PRACTICE_IDS.items()):
        sets[name] = f"mi.id = any(%(ids{index})s)"
        values[f"ids{index}"] = known[name] if known and name in known else find(conn, user_id)
    names = list(sets)
    columns = ", ".join(
        f"count(*) filter (where {sets[name]})::int as total{index},"
        f" count(*) filter (where ({sets[name]})"
        f" and (pp.next_due is null or pp.next_due <= %(today)s))::int as ready{index}"
        for index, name in enumerate(names)
    )
    row = conn.execute(
        f"select {columns} {MINE} {where}", values | {"user_id": user_id, "today": today}
    ).fetchone()
    return {
        name: {"practice": name, "total": row[f"total{index}"], "ready": row[f"ready{index}"]}
        for index, name in enumerate(names)
    }


def puzzle_ids(conn: Connection, user_id: UUID, only: PuzzleFilter) -> list[int]:
    where, values = only.where(conn, user_id)
    rows = conn.execute(f"select mi.id {MINE} {where}", values | {"user_id": user_id})
    return [row["id"] for row in rows]


_kept = Newest()


def build(
    conn: Connection,
    user_id: UUID,
    today: date,
    time_class: str | None = None,
    color: str | None = None,
    since: date | None = None,
) -> dict:
    """`time_class` is the most played one if it's left out, or "all".

    Only the puzzle counts change without a change in the games. The rest is kept."""
    about = (time_class, color, since)
    found, only, known = _kept.get(
        conn, user_id, about, lambda: from_games(conn, user_id, *about)
    )
    if not found["sections"]:
        return found
    counts = practice_counts(conn, user_id, only, today, known)
    return found | {"sections": [
        section | {
            "practice": [counts[name] for name in section["practice"] if name in counts],
            "tactics": [row | {"practice": counts[row["practice"]]} for row in section["tactics"]],
        }
        for section in found["sections"]
    ]}


def from_games(
    conn: Connection, user_id: UUID, time_class: str | None, color: str | None, since: date | None
) -> tuple[dict, PuzzleFilter, dict[str, list[int]]]:
    """The page with only the names of its puzzle sets, its filter, and the mistakes in the
    sets that are worked out in Python."""
    types = conn.execute(
        "select g.time_class, count(*) filter (where g.status = 'second') as checked,"
        f" count(*) as games {FROM_GAMES} group by g.time_class"
        " order by checked desc, games desc, g.time_class",
        {"user_id": user_id},
    ).fetchall()
    played = [row["time_class"] for row in types if row["time_class"]]
    chosen = time_class or (played[0] if played else "all")
    only = PuzzleFilter(
        time_class=None if chosen == "all" else chosen, color=color, since=since
    )
    where, values = only.where(conn, user_id)
    values |= {"user_id": user_id, "min_games": MIN_GAMES}
    count = conn.execute(
        "select count(*)::int as total, count(*) filter (where g.status = 'second')::int"
        " as checked, count(*) filter (where g.status = 'failed')::int as failed,"
        " min(g.date_played) filter (where g.status = 'second') as first_played,"
        f" max(g.date_played) filter (where g.status = 'second') as last_played"
        f" {FROM_GAMES} {where}",
        values,
    ).fetchone()
    result = {
        "all_games": sum(row["games"] for row in types),
        "time_class": chosen,
        "time_classes": played,
        "games": count,
        "clock": "ok",
        "sections": [],
    }
    if count["checked"] == 0:
        return result, only, {}

    clock, think = CLOCK_STEPS.get(chosen), THINK_STEPS.get(chosen)
    values |= {f"c{i}": clock[i] if clock else None for i in range(4)}
    values |= {f"t{i}": think[i] if think else None for i in range(2)}
    games = conn.execute(MOVES.format(where=where), values).fetchall()
    sections = [
        chances_section(games), ahead_section(games), behind_section(games),
        phase_section(games),
    ]
    if chosen == "all":
        result["clock"] = "mixed"
    else:
        pace = conn.execute(PACE.format(where=where), values).fetchall() if clock else []
        if pace or any(game[f"{name}_moves"] for game in games for name in ("low", "enough")):
            flagged = conn.execute(LOST_ON_TIME.format(where=where), values).fetchone()
            sections.insert(0, time_section(games, pace, flagged, chosen))
            sections.insert(4, think_section(games, chosen))
        else:
            result["clock"] = "none"
    puzzles, kinds = puzzle_ids(conn, user_id, only), clarity.for_user(conn, user_id)
    sections.insert(-1, clarity_section(Counter(kinds.get(id) for id in puzzles)))
    tactics = motifs.for_user(conn, user_id)
    known = motifs.by_family(tactics) | {
        name: [id for id, kind in kinds.items() if kind == name] for name in ("obvious", "subtle")
    }
    found = motifs.chances(conn, where, values)
    sections.insert(-1, tactics_section(puzzles, tactics, found))

    # The clear weakness with the most bad moves to win back leads the page.
    lead = max(sections, key=lambda section: section["extra"])
    if lead["extra"] > 0:
        lead["lead"] = True
        sections.remove(lead)
        sections.insert(0, lead)

    if summary := getattr(openings, "summary", None):
        rows = [
            {name: row[name] for name in ("color", "name", "games", "won", "lost", "draw", "line")}
            for row in summary(conn, user_id, time_class=only.time_class, since=since)
            if color in (None, row["color"])
        ]
        if rows:
            sections.append(openings_section(rows))
    return result | {"sections": sections}, only, known


@router.get("/api/insights")
def insights(
    today: date,
    time_class: Literal["all", "bullet", "blitz", "rapid", "classical", "daily"] | None = None,
    color: Literal["white", "black"] | None = None,
    since: date | None = None,
):
    with connect() as conn:
        return build(conn, current_user_id(), today, time_class, color, since)
