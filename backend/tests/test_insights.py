import re
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from app import main
from app.features import insights, puzzles

from .conftest import USER_A, USER_B

TODAY = datetime.now(timezone.utc).date()
PLIES = 40


@pytest.fixture
def client(conn):
    return TestClient(main.app)


def add_games(conn, count, bad=lambda game, move: False, user=USER_A, color="white", **game):
    """Middlegames of 20 moves each. `bad` says which of the user's moves are blunders,
    each with a puzzle. The clock falls from 180 s: 100 s after move 10 and 0 at the end,
    while the opponent always has 180 s."""
    row = {
        "result": color, "time_class": "blitz", "base_time": 180, "status": "second",
        "date_played": datetime(2026, 1, 1, tzinfo=timezone.utc), "clocks": True,
        "phase": "middlegame", "win": 50, "their_label": "good", "spent": 5,
    } | game
    for number in range(count):
        game_id = conn.execute(
            "insert into public.games (source, result, time_class, base_time, increment,"
            " ply_count, pgn, final_fen, status, date_played)"
            " values ('pgn', %(result)s, %(time_class)s, %(base_time)s, 0, 40, '', '',"
            " %(status)s, %(date_played)s) returning id", row).fetchone()["id"]
        conn.execute("insert into public.user_games values (%s, %s, null, %s)",
                     (user, game_id, color))
        for ply in range(1, PLIES + 1):
            mine, move = (ply % 2 == 1) == (color == "white"), (ply + 1) // 2
            label = ("blunder" if bad(number, move) else "good") if mine else row["their_label"]
            clock = (max(0, 200 - 10 * move) if mine else 180) if row["clocks"] else None
            move_id = conn.execute(
                "insert into public.moves (game_id, ply, color, san, uci, fen_before,"
                " clock_seconds, time_spent, cp_after, win_before, label, phase)"
                " values (%s, %s, %s, 'e4', 'e2e4', 'x', %s, %s, 0, %s, %s, %s) returning id",
                (game_id, ply, "white" if ply % 2 else "black", clock,
                 row["spent"] if row["clocks"] else None, row["win"], label, row["phase"]),
            ).fetchone()["id"]
            if mine and label == "blunder":
                conn.execute(
                    "insert into public.mistakes (game_id, move_id, top_moves, is_puzzle)"
                    " values (%s, %s, %s, true)", (game_id, move_id, Jsonb([])))


def load(client, **only):
    response = client.get("/api/insights", params={"today": str(TODAY)} | only)
    assert response.status_code == 200, response.text
    return response.json()


def section(found, key):
    return next((item for item in found["sections"] if item["key"] == key), None)


def group(rows):
    """[(moves, bad), ...] per game for groups a and b."""
    return [
        {"a_moves": a[0], "a_bad": a[1], "b_moves": b[0], "b_bad": b[1]} for a, b in rows
    ]


def test_compare_needs_enough_of_everything():
    state = lambda rows: insights.compare(group(rows), "a", "b")["state"]
    assert state([((10, 2), (10, 2))] * 20) == "same"
    assert state([((10, 2), (10, 2))] * 19) == "few"  # games
    assert state([((4, 2), (10, 2))] * 20) == "few"  # moves
    assert state([((10, 2), (10, 0))] * 20) == "few"  # bad moves on one side
    assert state([]) == "few"


def test_compare_direction_and_extra():
    rows = [((10, 3 + n % 2), (10, n % 2 + 1)) for n in range(40)]
    found = insights.compare(group(rows), "a", "b")
    assert found["state"] == "more" and found["low"] < found["ratio"] < found["high"]
    assert found["ratio"] == pytest.approx(140 / 60) and found["extra"] == pytest.approx(80)
    turned = insights.compare(group([(b, a) for a, b in rows]), "a", "b")
    assert turned["state"] == "less" and turned["ratio"] == pytest.approx(60 / 140)


def test_one_wild_game_is_not_a_pattern():
    """All the extra bad moves come from one game, so the range has to be wide."""
    rows = [((10, 1), (10, 1))] * 30 + [((40, 40), (10, 1))]
    assert insights.compare(group(rows), "a", "b")["state"] == "same"


def test_compare_pace():
    pace = lambda behind, ahead: [{"move": 20, "behind": behind, "in_front": ahead}]
    states = [insights.compare_pace(pace(*sides)) for sides in ((18, 2), (2, 18), (11, 9), (9, 2))]
    assert states == ["less", "more", "same", "few"]
    assert insights.compare_pace([]) == "few"


def test_steps_match_the_practice_sets():
    """The bars and the puzzles have to mean the same by "low on time"."""
    for name, steps, index in (
        ("low-time", insights.CLOCK_STEPS, 2), ("long-think", insights.THINK_STEPS, 1),
    ):
        limits = dict(re.findall(r"when '(\w+)' then (\d+)", puzzles.PRACTICE[name]))
        assert limits == {kind: str(values[index]) for kind, values in steps.items()}


def test_words():
    assert insights.spans((10, 60, 120)) == [
        "Under 10 s", "10 s to 1 min", "1 min to 2 min", "2 min or more"]
    said = [insights.how_often(rate) for rate in (0.297, 0.1, 0.99)]
    assert said == ["about 3 times in 10", "about 1 time in 10", "nearly every time"]


def test_time_trouble_leads(conn, client):
    """Bad moves in half of the moves under a minute, and in a few with more time."""
    add_games(conn, 30, lambda game, move: move > 15 and (move + game) % 2 == 0 or move == 3)
    found = load(client)
    first = found["sections"][0]
    assert first["key"] == "low-time" and first["lead"]
    assert first["headline"].startswith("You run low on time before your opponents, and you slip")
    assert [item["lead"] for item in found["sections"]].count(True) == 1
    bars = {bar["name"]: bar for bar in first["groups"][0]["bars"]}
    # 200 - 10 * move, so 50 s and less are left before moves 16 to 20.
    assert bars["30 s to 1 min"]["moves"] == 90 and bars["2 min or more"]["moves"] == 270
    assert not bars["30 s to 1 min"]["enough"] and bars["2 min or more"]["enough"]
    assert sum(bar["blunders"] for bar in bars.values()) == 30 * 1 + 75
    at = next(point for point in first["pace"] if point["move"] == 10)
    assert (at["you"], at["them"], at["games"]) == (100, 180, 30)


def test_games_lost_on_time(conn, client):
    add_games(conn, 12)
    conn.execute("update public.games set ended = 'timeout', result = 'black'")
    conn.execute("update public.moves set win_after = 50")
    # The last move is Black's: 90 for them is losing for the user.
    conn.execute("update public.moves set win_after = 90 where ply = 40 and game_id in"
                 " (select id from public.games order by id limit 5)")
    note = section(load(client), "low-time")["note"]
    assert note == "You lost 12 games on time. In 5 of them you were already losing."
    conn.execute("update public.games set result = 'white' where id > 9")
    assert section(load(client), "low-time")["note"] is None  # too few to say anything


def test_no_claim_without_a_difference(conn, client):
    add_games(conn, 30, lambda game, move: (move + game) % 5 == 0)
    found = load(client)
    assert not any(item["lead"] for item in found["sections"])
    assert section(found, "low-time")["headline"] == "You use your time faster than your opponents"
    assert section(found, "chances")["headline"] == insights.FEW


def test_few_games(conn, client):
    add_games(conn, 3, lambda game, move: move > 10)
    found = load(client)
    for key in ("low-time", "chances", "ahead", "long-think", "phase"):
        assert section(found, key)["headline"] == insights.FEW
        assert not section(found, key)["lead"] and not section(found, key)["split"]


def test_missed_chances_and_leads(conn, client):
    add_games(conn, 25, lambda game, move: move % 3 == 0, their_label="blunder", win=85,
              result="black")
    add_games(conn, 25, lambda game, move: (move + game) % 10 == 0)
    found = load(client)
    chances, ahead = section(found, "chances"), section(found, "ahead")
    assert chances["headline"].endswith("about 3 times in 10")
    assert [bar["moves"] for bar in chances["groups"][0]["bars"]] == [475, 525]
    assert ahead["headline"] == "You won 0 of the 25 games where you were clearly winning"
    assert {part["name"]: part["count"] for part in ahead["split"]} == {
        "Won": 0, "Draw": 0, "Lost": 25}


def test_saved_games(conn, client):
    add_games(conn, 18, lambda game, move: move == 5, win=20, result="black")
    add_games(conn, 1, win=5)
    add_games(conn, 30, lambda game, move: move == 5, win=31, result="black")  # only worse
    assert section(load(client), "behind")["headline"] == insights.FEW
    add_games(conn, 1, win=15, result="draw")
    behind = section(load(client), "behind")
    assert behind["headline"] == "You saved 2 of the 20 games where you were clearly losing"
    assert [part["count"] for part in behind["split"]] == [1, 1, 18]
    assert behind["practice"] == [{"practice": "behind", "total": 18, "ready": 18}]
    assert not behind["groups"] and not behind["lead"]


def test_decided_positions_do_not_count(conn, client):
    add_games(conn, 25, win=95)
    phases = section(load(client), "phase")["groups"][0]["bars"]
    assert [bar["moves"] for bar in phases] == [0, 0, 0]


def test_only_checked_games_count(conn, client):
    add_games(conn, 2)
    add_games(conn, 3, status="first")
    add_games(conn, 1, status="failed")
    found = load(client)
    games = found["games"]
    assert (games["total"], games["checked"], games["failed"]) == (6, 2, 1)
    assert section(found, "phase")["groups"][0]["bars"][1]["games"] == 2


def test_nothing_to_show(conn, client):
    assert load(client) | {"games": None} == {
        "all_games": 0, "time_class": "all", "time_classes": [], "games": None, "clock": "ok",
        "sections": []}
    add_games(conn, 2, status="pending")
    found = load(client)
    assert (found["all_games"], found["games"]["checked"], found["sections"]) == (2, 0, [])
    assert load(client, color="black")["games"]["total"] == 0


def test_missing_clocks(conn, client):
    add_games(conn, 2, clocks=False, base_time=None)
    found = load(client)
    assert found["clock"] == "none"
    assert section(found, "low-time") is None and section(found, "long-think") is None
    assert section(found, "phase")
    add_games(conn, 1, time_class="daily", clocks=False, base_time=None)
    assert load(client, time_class="daily")["clock"] == "none"


def test_game_types_are_not_mixed(conn, client):
    add_games(conn, 3)
    add_games(conn, 5, time_class="rapid", status="pending")
    add_games(conn, 1, time_class="rapid")
    found = load(client)
    assert found["time_class"] == "blitz"  # the most games that are ready
    assert found["time_classes"] == ["blitz", "rapid"] and found["games"]["total"] == 3
    both = load(client, time_class="all")
    assert both["games"]["checked"] == 4 and both["clock"] == "mixed"
    assert section(both, "low-time") is None
    assert "2 minutes" in section(load(client, time_class="rapid"), "low-time")["about"]


def test_practice_counts_match_the_puzzle_page(conn, client, monkeypatch):
    add_games(conn, 4, lambda game, move: move % 4 == 0, their_label="blunder", spent=9)
    add_games(conn, 3, lambda game, move: move % 5 == 0, color="black", win=80, phase="endgame")
    add_games(conn, 2, lambda game, move: move == 1, time_class="rapid", phase="opening",
              date_played=datetime(2025, 1, 1, tzinfo=timezone.utc))
    ids = [row["id"] for row in conn.execute("select id from public.mistakes order by id")]
    conn.execute(
        "insert into public.puzzle_progress values (%s, %s, %s, 3, 1), (%s, %s, %s, 1, 0)",
        (USER_A, ids[0], date(2100, 1, 1), USER_A, ids[1], TODAY))
    monkeypatch.setitem(puzzles.PRACTICE_IDS, "obvious", lambda _conn, _user: ids[:7])
    monkeypatch.setitem(puzzles.PRACTICE_IDS, "subtle", lambda _conn, _user: [])
    for only in ({}, {"color": "white"}, {"time_class": "blitz", "color": "black"},
                 {"since": "2025-06-01"}, {"time_class": "rapid"}):
        chosen = puzzles.PuzzleFilter(
            time_class=only.get("time_class"), color=only.get("color"),
            since=date.fromisoformat(only["since"]) if "since" in only else None)
        counts = insights.practice_counts(conn, USER_A, chosen, TODAY)
        assert set(counts) == set(puzzles.PRACTICE) | set(puzzles.PRACTICE_IDS)
        for name, found in counts.items():
            page = client.get("/api/puzzles/next", params={
                "today": str(TODAY), "practice": name} | only).json()
            assert (found["total"], found["ready"]) == (
                page["total"], page["due"] + page["fresh"]), (name, only)


def test_obvious_or_subtle(conn, client, monkeypatch):
    add_games(conn, 1, lambda game, move: move <= 6)
    ids = [row["id"] for row in conn.execute("select id from public.mistakes order by id")]
    kinds = dict(zip(ids, ["obvious", "obvious", "subtle", None, None]))  # one is missing
    monkeypatch.setattr(insights, "clarity", SimpleNamespace(for_user=lambda _conn, _user: kinds))
    for kind in ("obvious", "subtle"):
        monkeypatch.setitem(puzzles.PRACTICE_IDS, kind, lambda _conn, _user, kind=kind: [
            number for number, found in kinds.items() if found == kind])
    found = section(load(client), "clarity")
    assert found["headline"] == "Your 6 puzzles: 2 obvious, 1 subtle, 3 neither"
    assert [part["count"] for part in found["split"]] == [2, 3, 1]
    assert [item["ready"] for item in found["practice"]] == [2, 1]


def test_tactics(conn, client, monkeypatch):
    add_games(conn, 1, lambda game, move: move <= 5)
    ids = [row["id"] for row in conn.execute("select id from public.mistakes order by id")]
    fork, pin, skewer = ({"kind": kind} for kind in ("fork", "pin", "skewer"))
    tactics = {
        ids[0]: {"missed": fork, "allowed": None},
        ids[1]: {"missed": None, "allowed": pin},
        ids[2]: {"missed": skewer, "allowed": pin},  # one puzzle, both ways
        ids[3]: {"missed": None, "allowed": None},
        ids[4] + 1: {"missed": fork, "allowed": None},  # not one of these puzzles
    }
    monkeypatch.setattr(insights.motifs, "for_user", lambda _conn, _user: tactics)
    many = {"chances": 20, "found": 15}
    monkeypatch.setattr(insights.motifs, "chances", lambda *_: {
        "free": many, "mate": {"chances": 19, "found": 2}})
    found = section(load(client), "tactics")
    assert found["headline"] == "3 of your 5 puzzles are about a tactic you missed or allowed"
    rows = [(row["name"], row["missed"], row["allowed"], row["practice"]["ready"])
            for row in found["tactics"]]
    assert rows == [("Pins and skewers", 1, 2, 2), ("Forks", 1, 0, 1)]
    assert "15 of 20" in found["note"] and "mate" not in found["note"]  # too few of those
    assert not found["lead"] and set(insights.TACTICS) == set(insights.motifs.FAMILIES)


def test_openings(conn, client, monkeypatch):
    add_games(conn, 1)
    asked = []

    def summary(_conn, user_id, time_class=None, since=None):
        asked.append((str(user_id), time_class, since))
        row = {"games": 2, "won": 1, "lost": 1, "draw": 0, "games_with_mistake": 1, "puzzles": 3}
        return [row | {"color": color, "name": f"{color} {n}", "line": ["e2e4"]}
                for n in range(4) for color in ("white", "black")]

    monkeypatch.setattr(insights.openings, "summary", summary, raising=False)
    rows = section(load(client, since="2025-01-01"), "openings")["openings"]
    assert len(rows) == 5 and rows[0]["line"] == ["e2e4"]
    assert asked == [(USER_A, "blitz", date(2025, 1, 1))]
    rows = section(load(client, color="white"), "openings")["openings"]
    assert [row["color"] for row in rows] == ["white"] * 4


def test_only_the_users_own_games(conn, client):
    add_games(conn, 2, lambda game, move: move == 5, user=USER_B)
    assert load(client)["all_games"] == 0
    add_games(conn, 1)
    found = load(client)
    assert found["all_games"] == found["games"]["checked"] == 1
    assert all(item["total"] == 0 for part in found["sections"] for item in part["practice"])


def test_bad_filters_are_refused(client):
    for wrong in ({"time_class": "x"}, {"color": "red"}, {"since": "soon"}):
        params = {"today": str(TODAY)} | wrong
        assert client.get("/api/insights", params=params).status_code == 422
