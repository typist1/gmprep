from datetime import date, datetime, timezone

import chess
import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import openings, puzzles
from app.features.importing import saving
from app.sites.parse import parse_pasted

from .conftest import USER_A, USER_B

SICILIAN = "1. e4 c5 2. Nf3 Nc6 3. d4 cxd4"
START = " ".join(chess.STARTING_FEN.split()[:4])


def add(conn, moves, color="white", result="1-0", checked=True, bad=None, user=USER_A, **values):
    """A game with every move analyzed as fine, except the `bad` ones: {ply: label}."""
    number = conn.execute("select count(*) as n from public.games").fetchone()["n"]
    link = f"https://www.chess.com/game/live/{number}"
    game = parse_pasted(f'[Link "{link}"]\n[Result "{result}"]\n\n{moves} {result}\n')
    game.time_class = values.get("time_class", "blitz")
    game.date_played = values.get("played", datetime(2026, 12, 1, tzinfo=timezone.utc))
    saving.save_game(conn, user, game, color)
    game_id = conn.execute("select max(id) as id from public.games").fetchone()["id"]
    if checked:
        conn.execute("update public.games set status = 'second' where id = %s", (game_id,))
        conn.execute(
            "update public.moves set cp_before = 0, cp_after = 0, win_before = 50, win_after = 50,"
            " win_lost = 0, label = 'good', best_move = 'a2a3' where game_id = %s",
            (game_id,),
        )
    for ply, label in (bad or {}).items():
        move = conn.execute(
            "update public.moves set label = %s, cp_after = case color when 'white' then -150"
            " else 150 end where game_id = %s and ply = %s returning id",
            (label, game_id, ply),
        ).fetchone()
        conn.execute(
            "insert into public.mistakes (game_id, move_id, top_moves, is_puzzle)"
            """ values (%s, %s, '[{"move": "h2h3", "cp": 0, "mate": null, "win": 50,"""
            """ "line": ["h2h3"]}]', %s)""",
            (game_id, move["id"], label != "inaccuracy"),
        )
    return game_id


def after(moves):
    board = chess.Board()
    for san in moves.split():
        board.push_san(san)
    return " ".join(board.fen().split()[:4])


def test_names():
    assert openings.name_of([START]) is None
    path = [START, after("e4"), after("e4 c5"), "x"]
    assert openings.name_of(path) == ("B20", "Sicilian Defense")
    assert openings.family_of("Sicilian Defense: Najdorf, English Attack") == "Sicilian Defense"
    assert openings.family_of("Vienna Gambit, with Max Lange Defense") == "Vienna Gambit"
    assert openings.family_of("King's Pawn Game") is None
    london = "Queen's Pawn Game: London System"
    assert openings.family_of(london) == london


def test_different_move_orders_meet(conn):
    first = add(conn, "1. d4 d5 2. c4 e6 3. Nc3")
    second = add(conn, "1. c4 e6 2. d4 d5 3. Nf3", result="0-1")
    found = openings.explore(conn, USER_A, "white")
    position = found["positions"][after("d4 d5 c4 e6")]
    assert (position["games"], position["won"], position["lost"]) == (2, 1, 1)
    assert sorted(position["visits"]) == [(first, 4), (second, 4)]
    assert {move["san"]: move["games"] for move in position["moves"]} == {"Nc3": 1, "Nf3": 1}
    assert after("d4 d5") not in found["positions"]  # only one game went there


def test_a_game_counts_once_per_position(conn):
    add(conn, "1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 Ng8 5. e4")
    add(conn, "1. Nf3 d5")
    start = openings.explore(conn, USER_A, "white")["positions"][START]
    assert start["games"] == 2 and start["moves"][0]["games"] == 2


def test_results_are_from_the_users_side(conn):
    add(conn, SICILIAN, "black", "0-1"), add(conn, SICILIAN, "black", "1/2-1/2")
    add(conn, SICILIAN, "white", "1-0")
    row = openings.explore(conn, USER_A, "black")["positions"][START]
    assert (row["games"], row["won"], row["lost"], row["draw"]) == (2, 1, 0, 1)


def test_what_moves_cost(conn):
    game = add(conn, SICILIAN, bad={3: "mistake"})
    add(conn, SICILIAN, checked=False)
    move = openings.explore(conn, USER_A, "white")["positions"][after("e4 c5")]["moves"][0]
    assert (move["san"], move["label"], move["cost"]) == ("Nf3", "mistake", 1.5)
    # Losing value with Stockfish's own favorite is noise.
    conn.execute("update public.moves set best_move = uci where game_id = %s", (game,))
    conn.execute("update public.games set claimed_at = null")  # like the worker, see kept.py
    move = openings.explore(conn, USER_A, "white")["positions"][after("e4 c5")]["moves"][0]
    assert (move["label"], move["cost"]) == ("good", 0)


def test_games_that_disagree():
    def judge(*labels, deeper=None):
        move = {"color": "white", "uci": "a", "best_move": "b", "mate_before": None}
        move |= {"mate_after": None, "cp_before": 0, "cp_after": -100}
        return openings._judge(
            [move | {"label": name, "better": name == deeper} for name in labels]
        )[0]

    assert judge("good", "mistake") == "good"
    assert judge("good", "mistake", None, "mistake") == "mistake"
    assert judge("good", "good", "mistake", deeper="mistake") == "mistake"


@pytest.mark.parametrize("side", [1, -1])
def test_cost_with_mates(side):
    def cost(before, after, mate_after=None):
        color = "white" if side == 1 else "black"
        move = {"color": color, "cp_before": before * side, "mate_before": None}
        mate = mate_after and mate_after * side
        return openings._cost(
            move | {"cp_after": None if mate_after else after * side, "mate_after": mate}
        )

    assert cost(100, -50) == 1.5
    assert cost(0, None, -3) == 10
    even = {"cp_before": 0, "mate_before": None, "cp_after": None}
    assert openings._cost({"color": "white", "mate_after": 0, **even}) == -10


def test_repeats_need_two_games(conn):
    add(conn, SICILIAN, bad={3: "inaccuracy"})
    assert openings.explore(conn, USER_A, "white")["repeats"] == []
    # Not checked yet, but the same move was already judged in the other game.
    add(conn, SICILIAN, checked=False), add(conn, "1. e4 c5 2. Nc3")
    [repeat] = openings.explore(conn, USER_A, "white")["repeats"]
    assert (repeat["times"], repeat["games"]) == (2, 3)
    assert repeat["line"] == ["e2e4", "c7c5"] and repeat["moves"][0]["san"] == "Nf3"
    for _ in range(2):
        add(conn, SICILIAN, "black", bad={3: "blunder"})
    assert openings.explore(conn, USER_A, "black")["repeats"] == []  # the opponent's


def test_unchecked_games(conn):
    add(conn, SICILIAN, checked=False), add(conn, SICILIAN, checked=False)
    start = openings.explore(conn, USER_A, "white")["positions"][START]
    assert (start["games"], start["checked"], start["games_with_mistake"]) == (2, 0, 0)
    assert start["eval"] is None and start["better"] is None
    assert (start["moves"][0]["label"], start["moves"][0]["cost"]) == (None, None)


def test_summary_agrees_with_the_explorer_and_puzzles(conn):
    add(conn, SICILIAN, bad={3: "blunder", 5: "mistake"}), add(conn, SICILIAN, bad={1: "mistake"})
    add(conn, "1. e4 c5 2. c3", "black", bad={2: "mistake"}), add(conn, "1. d4 d5 2. Bf4 c5")
    rows = openings.summary(conn, USER_A)
    assert [(row["color"], row["name"], row["games"]) for row in rows] == [
        ("white", "Sicilian Defense", 2),
        ("white", "Queen's Pawn Game: Accelerated London System", 1),
        ("black", "Sicilian Defense", 1),
    ]
    sicilian = rows[0]
    assert sicilian["line"] == ["e2e4", "c7c5"]
    # The mistake on move 1 came before the Sicilian.
    assert (sicilian["games_with_mistake"], sicilian["puzzles"]) == (1, 2)
    shown = openings.explore(conn, USER_A, "white")["positions"][after("e4 c5")]
    for name in ("games", "won", "lost", "draw", "games_with_mistake", "puzzles"):
        assert shown[name] == sicilian[name]
    only = puzzles.PuzzleFilter(color="white", position=after("e4 c5"), max_ply=openings.MAX_PLY)
    assert puzzles.pick(conn, USER_A, date(2026, 12, 2), only)["total"] == 2
    # Practiced ones that aren't due yet don't count, as on the puzzle page.
    picked = puzzles.pick(conn, USER_A, date(2026, 12, 2), only)["id"]
    puzzles.record(conn, USER_A, picked, True, date(2026, 12, 2))
    for day, left in ((date(2026, 12, 3), 1), (date(2026, 12, 5), 2)):
        found = openings.explore(conn, USER_A, "white", today=day)["positions"][after("e4 c5")]
        only_now = puzzles.pick(conn, USER_A, day, only)
        assert found["puzzles"] == only_now["due"] + only_now["fresh"] == left


def test_filters_and_other_users(conn):
    old = datetime(2025, 1, 1, tzinfo=timezone.utc)
    add(conn, SICILIAN), add(conn, SICILIAN, time_class="bullet"), add(conn, SICILIAN, played=old)
    add(conn, SICILIAN, user=USER_B)
    client = TestClient(main.app)

    def total(**params):
        return client.get("/api/openings", params={"color": "white"} | params).json()["total"]

    assert total() == 3
    assert total(time_class="bullet") == 1
    assert total(since="2026-01-01") == 2
    assert total(color="black") == 0
    assert client.get("/api/openings", params={"color": "red"}).status_code == 422
    assert len(openings.explore(conn, USER_B, "white")["games"]) == 1


def test_nothing_imported(conn):
    found = openings.explore(conn, USER_A, "white")
    assert (found["all_games"], found["total"], found["positions"]) == (0, 0, {})
    assert openings.summary(conn, USER_A) == []
