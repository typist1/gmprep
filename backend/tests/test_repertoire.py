import chess
import pytest
from fastapi.testclient import TestClient

from app import main
from app.features.openings import load_games, visits_to
from app.features.repertoire import cards, lines
from app.features.repertoire.games import left_at, suggest
from app.features.repertoire.lines import Lines, START
from app.features.repertoire.overview import overview
from app.features.repertoire.pgn import from_pgn, to_pgn

from .conftest import USER_A, USER_B
from .test_openings import add, after


def book(*texts, color="white"):
    """The user's moves in these lines, like "e4 e5 Nf3"."""
    saved = {}
    for text in texts:
        board = chess.Board()
        for san in text.split():
            move = board.parse_san(san)
            if lines.is_mine(board.epd(), color):
                saved[board.epd()] = move.uci()
            board.push(move)
    return saved


def uci(text):
    board = chess.Board()
    return [board.push_san(san).uci() for san in text.split()]


@pytest.fixture
def client(conn):
    return TestClient(main.app)


def post(client, path, **body):
    return client.post(f"/api/repertoire/{path}", json=body)


def save(client, saved):
    moves = [{"position": at, "move": move} for at, move in saved.items()]
    return post(client, "moves", moves=moves)


# --- Lines ---


def test_ways_into_a_position_share_one_answer():
    saved = book("d4 Nf6 c4 e6 Nc3", "d4 e6 c4")
    found = Lines(saved, "white")
    # 1. d4 e6 2. c4 Nf6 meets 1. d4 Nf6 2. c4 e6, so its answer is there without saving it.
    assert found.answers(after("d4 e6 c4")) == ["g8f6"]
    assert len(found.mine) == 4 and found.aside == []


def test_changing_a_move_sets_the_rest_aside():
    saved = book("e4 e5 Nf3 Nc6 Bb5") | book("e4 e5 Bc4")
    found = Lines(saved, "white")
    assert list(found.mine) == [START, after("e4 e5")]
    assert found.aside == [after("e4 e5 Nf3 Nc6")]
    again = Lines(saved | book("e4 e5 Nf3"), "white")
    assert again.aside == [] and len(again.mine) == 3


def test_both_colors_stay_apart():
    saved = book("e4 e5 Nf3") | book("e4 c5 Nf3 d6", color="black")
    assert len(Lines(saved, "white").mine) == 2
    black = Lines(saved, "black")
    assert list(black.mine.values()) == [uci("e4"), uci("e4 c5 Nf3")]
    assert Lines(book("e4 e5"), "black").theirs == {}  # nothing chosen yet


def test_moves_that_go_in_circles_end():
    found = Lines(book("Nf3 Nf6 Ng1 Ng8"), "white")
    assert len(found.mine) == 2


def test_cards_follow_lines_and_keep_their_key(conn):
    for _ in range(2):
        add(conn, "1. e4 c5 2. Nf3")
    add(conn, "1. e4 e5 2. Nf3")
    lines.save(conn, USER_A, book("e4 e5 Nf3 Nc6 Bb5", "e4 c5 Nf3"))
    found = cards(conn, USER_A, "white")
    assert [card["line"] for card in found] == [
        [], uci("e4 c5"), uci("e4 e5"), uci("e4 e5 Nf3 Nc6"),
    ]
    assert [card["games"] for card in found] == [3, 2, 1, 0]
    lines.remove(conn, USER_A, after("e4 c5"))
    left = cards(conn, USER_A, "white")
    assert {(c["position"], c["move"]) for c in left} < {(c["position"], c["move"]) for c in found}
    assert len(left) == 3
    assert cards(conn, USER_B, "white") == cards(conn, USER_A, "black") == []


# --- Saving ---


def test_removing_takes_what_only_it_led_to(conn):
    saved = book("d4 Nf6 c4 e6 Nc3", "d4 e6 c4")
    lines.save(conn, USER_A, saved)
    before = lines.remove(conn, USER_A, after("d4 Nf6"))
    # 1. d4 e6 2. c4 Nf6 still leads to 3. Nc3.
    assert before == [{"position": after("d4 Nf6"), "move": "c2c4"}]
    lines.save(conn, USER_A, {row["position"]: row["move"] for row in before})
    assert lines.load(conn, USER_A) == saved
    assert len(lines.remove(conn, USER_A, START)) == 4
    assert lines.load(conn, USER_A) == {}


def test_removing_leaves_what_was_already_aside(conn):
    lines.save(conn, USER_A, book("e4 e5 Nf3 Nc6 Bb5") | book("e4 e5 Bc4"))
    lines.remove(conn, USER_A, after("e4 e5"))
    assert set(lines.load(conn, USER_A)) == {START, after("e4 e5 Nf3 Nc6")}


def test_saving_and_undoing(client):
    assert save(client, book("e4")).json() == {"before": [{"position": START, "move": None}]}
    changed = save(client, book("d4")).json()["before"]
    assert changed == [{"position": START, "move": "e2e4"}]
    assert save(client, book("d4")).json()["before"] == []
    assert post(client, "moves", moves=changed).status_code == 200
    assert client.get("/api/repertoire/moves").json() == {START: "e2e4"}
    save(client, {START: None})
    assert client.get("/api/repertoire/moves").json() == {}


@pytest.mark.parametrize(
    "position, move",
    [
        (START, "e2e5"),
        (START, "e7e5"),  # the other side's
        (START, "nonsense"),
        ("nonsense", "e2e4"),
        ("8/8/8/8/8/8/8/8 w - -", "e2e4"),
        (START + " 0 1", "e2e4"),
        ("x" * 200, "e2e4"),
    ],
)
def test_refuses_what_cannot_be_played(client, position, move):
    assert save(client, {position: move}).status_code == 422
    assert client.get("/api/repertoire/moves").json() == {}


def test_positions_are_stored_one_way(client):
    # The same position with an en passant square that no pawn can use.
    save(client, {after("e4").replace(" -", " e3"): "e7e5"})
    assert client.get("/api/repertoire/moves").json() == {after("e4"): "e7e5"}


def test_users_do_not_see_each_other(conn, client):
    lines.save(conn, USER_B, book("d4"))
    game = add(conn, "1. e4 e5", user=USER_B)
    assert client.get("/api/repertoire/moves").json() == {}
    assert client.get("/api/repertoire?color=white").json()["moves"] == 0
    assert post(client, "remove", position=START).json() == {"before": []}
    assert client.get(f"/api/repertoire/games/{game}").status_code == 404
    save(client, book("e4"))
    assert lines.load(conn, USER_B) == book("d4")


# --- Games against the lines ---


@pytest.mark.parametrize(
    "game, expected",
    [
        ("1. e4 e5 2. Nf3 Nc6 3. Bb5", None),
        ("1. e4 e5 2. Nf3", None),
        ("1. e4 c5", ("opponent", 2)),
        ("1. d4 d5", ("me", 1)),
        ("1. e4 e5 2. Nf3 Nc6 3. Bc4", ("me", 5)),
        ("1. e4 c5 2. Nf3", ("opponent", 2)),
        ("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4", ("end", 6)),
        ("1. e4 Nc6 2. Nf3 e5 3. Bb5", None),  # comes back by another move order
        ("1. e4 Nc6 2. Nf3 e5 3. Bc4", ("me", 5)),
        ("1. e4 Nc6 2. d4 d5 3. e5", ("opponent", 2)),
    ],
)
def test_where_a_game_left(conn, client, game, expected):
    save(client, book("e4 e5 Nf3 Nc6 Bb5"))
    game_id = add(conn, game)
    left = client.get(f"/api/repertoire/games/{game_id}").json()["left"]
    assert (left and (left["by"], left["ply"])) == expected
    [loaded] = load_games(conn, USER_A, "white")
    assert left_at(loaded["moves"], Lines(lines.load(conn, USER_A), "white")) == left


def test_where_a_black_game_left(conn, client):
    save(client, book("e4 c5 Nf3 d6", color="black"))
    for game, by, ply in (("1. d4 d5", "opponent", 1), ("1. e4 e5", "me", 2)):
        game_id = add(conn, game, "black")
        left = client.get(f"/api/repertoire/games/{game_id}").json()["left"]
        assert (left["by"], left["ply"]) == (by, ply)
    white = add(conn, "1. e4 c5")  # no lines as White
    assert client.get(f"/api/repertoire/games/{white}").json() == {"moves": 0, "left": None}


def test_overview(conn, client):
    old = [add(conn, "1. e4 c5 2. Nc3 Nc6"), add(conn, "1. e4 c5 2. Nf3 d6")]
    slip = add(conn, "1. e4 e5 2. Nc3 Nf6")
    last = add(conn, "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6")
    save(client, book("e4 e5 Nf3 Nc6 Bb5"))
    found = client.get("/api/repertoire?color=white").json()
    assert (found["moves"], found["lines"], found["aside"]) == (3, 1, [])
    assert found["games"] == {"total": 4, "opponent": 2, "me": 1, "end": 1}
    assert [(row["line"], row["games"], row["ends"]) for row in found["gaps"]] == [
        (uci("e4 c5"), 2, False), (uci("e4 e5 Nf3 Nc6 Bb5 a6"), 1, True),
    ]
    assert found["gaps"][0]["visits"] == [[old[1], 2, "c5"], [old[0], 2, "c5"]]
    assert found["gaps"][1]["visits"] == [[last, 6, "a6"]]
    [row] = found["slips"]
    assert (row["san"], row["played"]) == ("Nf3", [{"san": "Nc3", "games": 1}])
    assert row["visits"] == [[slip, 3, "Nc3"]]
    assert found["replies"][after("e4")] == [{"uci": "e7e5", "san": "e5", "answer": "Nf3"}]
    assert [(row["name"], row["moves"]) for row in found["openings"]] == [
        ("King's Knight Opening: Normal Variation", 1)
    ]


def test_a_mate_is_not_a_gap(conn):
    lines.save(conn, USER_A, book("f3 e5 g4"))
    add(conn, "1. f3 e5 2. g4 Qh4#", result="0-1")
    assert overview(conn, USER_A, "white")["gaps"] == []


# --- A start from the user's games ---


def suggested(conn, saved=None):
    found = suggest(visits_to(load_games(conn, USER_A, "white")), saved or {}, "white")
    return {row["name"]: [(line["line"], line["new"]) for line in row["lines"]] for row in found}


def test_suggests_what_i_usually_play(conn):
    for _ in range(3):
        add(conn, "1. e4 c5 2. Nf3 d6 3. d4")
    add(conn, "1. e4 c5 2. Nc3 Nc6"), add(conn, "1. e4 e5 2. Nf3")
    line = uci("e4 c5 Nf3 d6 d4")
    assert suggested(conn) == {"Sicilian Defense": [(line, 3)]}
    assert suggested(conn, book("e4 c5 Nf3")) == {"Sicilian Defense": [(line, 1)]}
    assert suggested(conn, book("e4 c5 Nf3 d6 d4")) == {}
    assert suggested(conn, book("e4 c5 Nc3")) == {}  # my own choice comes first


def test_never_suggests_a_bad_or_unanalyzed_move(conn):
    for _ in range(4):
        add(conn, "1. e4 e5 2. Bc4 Nf6", bad={3: "mistake"})
    for _ in range(3):
        add(conn, "1. e4 e5 2. Nf3 Nc6")
    assert suggested(conn) == {"King's Knight Opening": [(uci("e4 e5 Nf3"), 2)]}
    conn.execute("update public.moves set label = null, cp_after = null")
    conn.execute("update public.games set claimed_at = null")  # like the worker, see kept.py
    assert suggested(conn) == {}


def test_results_can_rule_a_move_out(conn):
    for _ in range(20):
        add(conn, "1. e4 e5", result="0-1")
    assert suggested(conn) == {}


# --- PGN ---


def test_pgn_round_trip():
    saved = book("d4 Nf6 c4 e6 Nc3 Bb4 e3", "d4 e6 c4", "d4 d5 c4 dxc4 e3")
    text = to_pgn(Lines(saved, "white"))
    moves, skipped = from_pgn(text, "white")
    assert moves == saved and not +skipped
    black = book("e4 c5 Nf3 d6", "d4 d5", color="black")
    assert from_pgn(to_pgn(Lines(black, "black")), "black")[0] == black
    assert from_pgn(to_pgn(Lines({}, "white")), "white")[0] == {}


def test_pgn_import(client):
    save(client, book("e4 e5 Nf3"))
    text = """[Event "a"]

1. e4 e5 (1... c5 2. Nf3 (2. c3 d5) 2... d6 3. d4) 2. Bc4 Nf6 3. d3 *

[FEN "4k3/8/8/8/8/8/8/4K2R w K - 0 1"]
[SetUp "1"]

1. O-O *
"""
    found = post(client, "pgn", color="white", pgn=text).json()
    assert (found["different"], found["others"], found["unreadable"]) == (1, 1, 1)
    # 3. d3 only follows 2. Bc4, and 3. e4 after 2. c3 only follows that.
    assert found["left_out"] == 1
    saved = client.get("/api/repertoire/moves").json()
    assert saved == book("e4 e5 Nf3", "e4 c5 Nf3 d6 d4")
    post(client, "moves", moves=found["before"])
    assert client.get("/api/repertoire/moves").json() == book("e4 e5 Nf3")
    exported = client.get("/api/repertoire/pgn?color=white")
    assert "1. e4 e5 2. Nf3 *" in exported.text


@pytest.mark.parametrize(
    "text",
    ["", "hello", '[FEN "nonsense"]\n\n1. e4 *', '[Variant "Crazyhouse"]\n\n1. e4 *', "1. -- e5 *"],
)
def test_pgn_without_lines(client, text):
    assert post(client, "pgn", color="white", pgn=text).status_code == 422
