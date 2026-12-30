import json

import chess
import pytest

from app.analysis import motifs
from app.analysis.motifs import tactics
from app.features import puzzles

from .conftest import USER_A, USER_B
from .test_puzzles import TODAY, attempt, best_move, client, ids, one_move  # noqa: F401


def flip(fen):
    return chess.Board(fen).mirror().fen()


def flip_line(line):
    return [move[0] + str(9 - int(move[1])) + move[2] + str(9 - int(move[3])) + move[4:]
            for move in line]


def missed(fen, best, played="h2h3", reply=("h7h6",), earlier=None):
    """What White missed. Black has to get the same answer from the mirrored position."""
    found = tactics(fen, played, [{"line": best.split()}], list(reply), earlier)["missed"]
    mirrored = tactics(
        flip(fen), flip_line([played])[0], [{"line": flip_line(best.split())}],
        flip_line(reply), earlier and flip(earlier))["missed"]
    assert (found and found["kind"]) == (mirrored and mirrored["kind"])
    return found


def test_fork():
    fen = "r3k3/7p/8/3N4/8/8/7P/6K1 w - - 0 1"
    found = missed(fen, "d5c7 e8d7 c7a8 d7c8")
    assert found == {"kind": "fork", "pieces": ["king", "rook"], "san": "Nc7+", "later": 0}
    assert missed(fen, "d5c7 e8d7 c7d5 d7c6") is None  # nothing was won
    # It hits the king and a pawn, and pawns don't count.
    assert missed("p3k3/7p/8/3N4/8/8/7P/6K1 w - - 0 1", "d5c7 e8d7 c7a8 d7c8") is None


def test_free_piece():
    loose = "6k1/7p/8/3r4/8/8/7P/3R2K1 w - - 0 1"
    found = missed(loose, "d1d5 g8g7")
    assert (found["kind"], found["how"], found["pieces"]) == ("hanging", "loose", ["rook"])
    # Protected, but by a pawn: an even trade of rooks wins nothing.
    assert missed("6k1/7p/4p3/3r4/8/8/7P/3R2K1 w - - 0 1", "d1d5 e6d5") is None
    cheap = missed("6k1/7p/4p3/3r4/8/2N5/7P/6K1 w - - 0 1", "c3d5 e6d5")
    assert (cheap["how"], cheap["by"]) == ("cheap", "knight")
    short = missed("3r2k1/7p/8/3n4/8/1Q6/7P/3R2K1 w - - 0 1", "d1d5 d8d5 b3d5 g8g7")
    assert short["how"] == "short"


def test_taking_back_is_not_a_tactic():
    before = "6k1/7p/2r5/3N4/8/8/7P/3R2K1 b - - 0 1"  # a knight on d5, about to be taken
    fen = "6k1/7p/8/3r4/8/8/7P/3R2K1 w - - 0 1"
    assert missed(fen, "d1d5 g8g7") is not None
    traded = before.replace("3N4", "3R4")  # rook for rook
    assert missed(fen, "d1d5 g8g7", earlier=traded) is None
    assert missed(fen, "d1d5 g8g7", earlier=before)["kind"] == "hanging"  # rook for a knight


def test_pins():
    # The pawn on g7 can't take on h6, because of the rook on g1.
    guard = missed("6k1/5pp1/7n/8/8/7Q/7P/6RK w - - 0 1", "h3h6 g8f8", played="h1g2",
                   reply=("g8h8",))
    assert (guard["how"], guard["pieces"]) == ("guard", ["knight", "pawn", "king"])
    new = missed("4k3/7p/2r5/8/8/8/P6P/5BK1 w - - 0 1", "f1b5 e8d7 b5c6 d7c6")
    assert (new["kind"], new["how"], new["pieces"]) == ("pin", "new", ["rook", "king"])
    attack = missed("4k3/7p/2n5/1B6/3P4/8/7P/6K1 w - - 0 1", "d4d5 e8e7 d5c6 e7d6")
    assert (attack["how"], attack["pieces"]) == ("attack", ["knight", "king"])
    # A queen pinned along a line can still take whatever pins it.
    fork = missed("3k4/3q3p/8/6N1/3r4/8/3Q3P/6K1 w - - 0 1", "d2d4 d7d4 g5e6 d8e8 e6d4 e8f8")
    assert (fork["kind"], fork["later"]) == ("fork", 1)


def test_skewer():
    found = missed("8/4k2p/8/8/4r3/8/7P/R5K1 w - - 0 1", "a1a7 e7f6 a7h7 f6g6")
    assert found is None
    found = missed("4r3/7p/8/4k3/8/8/7P/R5K1 w - - 0 1", "a1e1 e5f6 e1e8 f6f7")
    assert (found["kind"], found["pieces"]) == ("skewer", ["king", "rook"])


def test_discovered():
    fen = "3q2k1/7p/8/8/3B4/8/7P/3R2K1 w - - 0 1"
    found = missed(fen, "d4f6 d8f6 d1d8 f6d8")
    assert found is None
    found = missed("3q3k/7p/8/8/3N4/8/7P/3R2K1 w - - 0 1", "d4f5 d8c8 f5e7 c8c7")
    assert found is None  # the queen got away
    found = missed("3q3k/7p/8/8/3N4/8/7P/3R2K1 w - - 0 1", "d4c6 h7h6 d1d8 h8g7")
    assert (found["kind"], found["pieces"]) == ("discovered", ["rook", "queen"])


def test_the_protector_is_taken_or_pulled_away():
    taken = missed("6k1/4p2p/5n2/3r4/8/8/3R3P/B5K1 w - - 0 1", "a1f6 e7f6 d2d5 g8f7")
    assert (taken["kind"], taken["pieces"]) == ("defender", ["knight", "rook"])
    pulled = missed("6k1/5r2/8/8/8/3B4/7P/5RK1 w - - 0 1", "d3h7 g8h7 f1f7 h7g6",
                    reply=("g8g7",))
    assert (pulled["kind"], pulled["pieces"]) == ("deflection", ["king", "rook"])


def test_trapped():
    fen = "6k1/7p/8/8/8/1P6/b1PK3P/8 w - - 0 1"
    assert missed(fen, "d2c3 g8g7 c3b2 g7g6") is None  # still on the board
    found = missed(fen, "d2c3 g8g7 c3b2 a2b3 b2b3 g7g6")
    assert (found["kind"], found["later"], found["pieces"]) == ("trapped", 1, ["bishop"])


def test_promotion():
    found = missed("8/2P3kp/8/8/8/8/7P/6K1 w - - 0 1", "c7c8q g7f6")
    assert (found["kind"], found["san"]) == ("promotion", "c8=Q")
    assert missed("2r5/3P2kp/8/8/8/8/7P/6K1 w - - 0 1", "d7d8q c8d8") is None


def test_mates():
    back_rank = missed("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "a1a8")
    assert (back_rank["kind"], back_rank["moves"]) == ("back-rank", 1)
    # The king is shut in by a king, not by its own pieces.
    assert missed("6k1/8/6K1/8/8/8/7P/R7 w - - 0 1", "a1a8", reply=("g8f8",))["kind"] == "mate"
    assert missed("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "a1a7 h7h6") is None


HUNG = ("6k1/7p/8/3r4/8/8/7P/2R3K1 w - - 0 1", "c1d1", [{"line": ["c1c3", "g8g7"]}])


def test_missed_and_allowed_are_different_things():
    found = tactics(*HUNG, ["d5d1", "g1g2"], None)
    assert found["missed"] is None
    assert (found["allowed"]["kind"], found["allowed"]["san"]) == ("hanging", "Rxd1+")


def test_only_when_the_other_move_avoids_it():
    fen, uci, _ = HUNG
    lost_anyway = [{"line": ["c1c5", "d5c5"]}]
    assert tactics(fen, uci, lost_anyway, ["d5d1", "g1g2"], None)["allowed"] is None


def test_nothing_saved():
    nothing = {"missed": None, "allowed": None}
    fen, uci, best = HUNG
    assert tactics(fen, uci, None, None, None) == nothing
    assert tactics(fen, uci, [], ["d5d1"], None) == nothing
    assert tactics(fen, uci, best, [], None) == nothing


@pytest.fixture
def mated(conn, client):  # noqa: F811
    """2. g4 allows Qh4 mate."""
    _, puzzle = ids(conn)
    conn.execute("update public.mistakes set punishing_line = %s where id = %s", ('["d8h4"]', puzzle))
    return puzzle


def test_for_user_and_practice(conn, client, mated):  # noqa: F811
    found = motifs.for_user(conn, USER_A)
    assert found[mated]["allowed"]["kind"] == "mate" and found[mated]["missed"] is None
    assert motifs.for_user(conn, USER_B) == {}
    page = client.get("/api/puzzles/next", params={"today": str(TODAY), "practice": "mate"}).json()
    assert (page["puzzle"]["id"], page["total"]) == (mated, 1)


def test_hidden_until_answered(conn, client, mated):  # noqa: F811
    puzzle = mated
    body = {"today": str(TODAY)}
    hidden = puzzles.load(conn, USER_A, puzzle)
    for response in (
        client.get(f"/api/puzzles/{puzzle}").json(),
        client.get("/api/puzzles/next", params=body | {"practice": "mate"}).json(),
        client.post(f"/api/puzzles/{puzzle}/hint", json=body).json(),
        attempt(client, puzzle, hidden["uci"]),
    ):
        assert "tactics" not in json.dumps(response) and "mate_after" not in json.dumps(response)
    solved = attempt(client, puzzle, best_move(conn, puzzle))
    assert solved["answer"]["move"]["tactics"]["allowed"]["moves"] == 1


def test_shown_in_the_review(conn, client, mated):  # noqa: F811
    game = conn.execute("select id from public.games").fetchone()["id"]
    moves = client.get(f"/api/games/{game}").json()["moves"]
    assert moves[2]["tactics"]["allowed"]["san"] == "Qh4#"
    assert not {"fen_before", "fen_earlier"} & set(moves[2])


@pytest.mark.parametrize("move, label, expected", [
    ("d1d5", "good", {"chances": 1, "found": 1}),
    ("h2h3", "blunder", {"chances": 1, "found": 0}),
])
def test_chances(conn, client, move, label, expected):  # noqa: F811
    """How often a free piece was taken, from pass 1 alone."""
    conn.execute(
        "update public.moves set fen_before = %s, best_move = 'd1d5', uci = %s, label = %s,"
        " win_before = 60 where ply = 3", ("6k1/7p/8/3r4/8/8/7P/3R2K1 w - - 0 1", move, label))
    conn.execute("update public.moves set best_move = null where ply = 1")
    conn.execute("update public.moves set fen_before = %s where ply = 2",
                 ("6k1/7p/3r4/8/8/8/7P/3R2K1 b - - 0 1",))
    values = {"user_id": USER_A}
    assert motifs.chances(conn, "", values)["free"] == expected
    assert motifs.chances(conn, "", {"user_id": USER_B})["free"]["chances"] == 0


def test_mates_kept(conn, client):  # noqa: F811
    def mate(before, after):
        conn.execute("update public.moves set mate_before = %s, mate_after = %s,"
                     " cp_before = null, cp_after = case when %s::int is null then 0 end"
                     " where ply = 3", (before, after, after))
        return motifs.chances(conn, "", {"user_id": USER_A})["mate"]

    assert mate(1, 0) == {"chances": 1, "found": 1}
    assert mate(3, 5) == {"chances": 1, "found": 1}
    assert mate(2, None) == {"chances": 1, "found": 0}
    assert mate(2, -4) == {"chances": 1, "found": 0}
    assert mate(-2, -1)["chances"] == mate(4, None)["chances"] == 0
