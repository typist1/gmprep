import json

import pytest

from app.analysis import clarity
from app.analysis.clarity import classify
from app.features import puzzles

from .conftest import USER_A, USER_B
from .test_puzzles import TODAY, attempt, best_move, client, ids, one_move  # noqa: F401

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# A rook each, facing each other on the d-file.
ROOKS = "3r2k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
ROOKS_BLACK = "3r2k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1"
BACK_RANK = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


def depths(gaps, first=1):
    """Evals where the played move is this much worse at each depth."""
    before = {str(depth): {"win": 50 + gap} for depth, gap in enumerate(gaps, first)}
    return {"before": before, "after": {depth: {"win": 50} for depth in before}}


EASY, HARD = depths([20] * 18), depths([2] * 10 + [20] * 8)


def rate(fen=START, uci="a2a3", lost=20.0, before=None, after=None, best=("e2e4", "e7e5"),
         reply=("e7e5",), evals=EASY):
    return classify(fen, uci, lost, before, after, [{"line": list(best)}], list(reply), evals)


# The rook could take the other one. Instead it walks onto a square where it gets taken.
HANGS = {"fen": ROOKS, "uci": "d1d7", "best": ("d1d8",), "reply": ("d8d7",)}
HANGS_BLACK = {"fen": ROOKS_BLACK, "uci": "d8d2", "best": ("d8d1",), "reply": ("d1d2",)}


@pytest.mark.parametrize("hangs", [HANGS, HANGS_BLACK])
def test_losing_a_piece_at_once_is_obvious(hangs):
    assert rate(**hangs) == "obvious"
    assert rate(**hangs, evals=HARD) is None  # Stockfish needed depth to see why


def test_short_mates_are_obvious():
    assert rate(BACK_RANK, "a1a7", before=1, best=("a1a8",)) == "obvious"
    assert rate(BACK_RANK, "a1a7", before=2) == "obvious"
    assert rate(after=-2) == "obvious"
    # Mates the other way round, or too long to be easy.
    assert rate(before=-1) is None and rate(after=1) is None
    assert rate(before=3) is None and rate(after=-3) is None
    black = {"fen": START.replace(" w ", " b "), "uci": "a7a6", "best": ("e7e5",), "reply": ("e2e4",)}
    assert rate(**black, before=-1) == "obvious" and rate(**black, after=2) == "obvious"


def test_quiet_loss_that_stockfish_sees_early_is_neither():
    assert rate(evals=EASY) is None


def test_only_deep_searches_see_it():
    assert rate(evals=HARD) == "subtle"
    assert rate(evals=depths([2] * 6 + [20] * 12)) is None  # in between


def test_one_odd_depth_changes_nothing():
    assert rate(evals=depths([2, 2, 25, 2, 2, 2, 2, 2, 25, 2] + [20] * 8)) == "subtle"
    assert rate(**HANGS, evals=depths([20, 20, 0, 20, 20, 20] + [20] * 12)) == "obvious"


def test_the_share_of_the_loss_counts():
    gaps = depths([4] * 18)
    assert rate(lost=6, **HANGS, evals=gaps) == "obvious"
    assert rate(lost=20, evals=gaps) == "subtle"


def test_even_trade_with_a_short_best_line_is_not_a_loss():
    # Without a recapture it is a loss. With one, the short best line must not make it look like one.
    trade = ("d8d1",)
    assert rate(ROOKS, "g1f1", best=("g2g3",), reply=trade) == "obvious"
    even = {"fen": "3r2k1/5ppp/8/8/8/8/4KPPP/3R4 w - - 0 1", "uci": "g2g3", "best": ("f2f3",)}
    assert rate(**even, reply=("d8d1", "e2d1", "g8f8")) is None


def test_missing_pieces_of_information():
    assert rate(evals=None) is None and rate(evals={"before": {}, "after": {}}) is None
    assert rate(evals={"before": EASY["before"], "after": {}}) is None
    assert rate(evals=depths([2] * 3)) is None  # never got to the later depths
    assert rate(evals=depths([2] * 4, first=5)) == "subtle"
    assert rate(lost=None) is None and rate(lost=4) is None
    assert classify(START, "a2a3", 20, None, None, None, None, EASY) is None
    assert rate(reply=(), evals=HARD) == "subtle"


def set_evals(conn, puzzle_id, evals):
    conn.execute(
        "update public.mistakes set eval_by_depth = %s where id = %s",
        (json.dumps(evals), puzzle_id),
    )
    # The worker always saves something on the game too, which is how a change is noticed.
    conn.execute(
        "update public.games set claimed_at = null"
        " where id = (select game_id from public.mistakes where id = %s)", (puzzle_id,)
    )


@pytest.fixture
def rated(conn, client):  # noqa: F811
    """1. f3 as subtle, and 2. g4, which allows Qh4 mate, as obvious."""
    first, second = ids(conn)
    set_evals(conn, first, depths([0] * 10 + [30] * 8))
    set_evals(conn, second, depths([30] * 18))
    conn.execute("update public.moves set cp_after = null, mate_after = -1 where ply = 3")
    return client


def test_for_user(conn, rated, monkeypatch):
    first, second = ids(conn)
    assert clarity.for_user(conn, USER_A) == {first: "subtle", second: "obvious"}
    assert clarity.for_user(conn, USER_B) == {}
    set_evals(conn, first, {"before": {"1": {"win": 50}}, "after": {}})
    assert clarity.for_user(conn, USER_A)[first] is None


def test_practice_sets(conn, rated, monkeypatch):
    first, second = ids(conn)

    def found(practice):
        query = {"today": str(TODAY), "practice": practice}
        return rated.get("/api/puzzles/next", params=query).json()

    assert (found("subtle")["puzzle"]["id"], found("subtle")["total"]) == (first, 1)
    assert (found("obvious")["puzzle"]["id"], found("obvious")["total"]) == (second, 1)
    monkeypatch.setenv("user_id", USER_B)
    assert found("obvious")["total"] == 0


def test_shown_in_the_review(conn, rated):
    game_id = conn.execute("select id from public.games").fetchone()["id"]
    moves = rated.get(f"/api/games/{game_id}").json()["moves"]
    assert [move["clarity"] for move in moves] == ["subtle", None, "obvious", None]
    assert "eval_by_depth" not in moves[0]


def test_hidden_until_the_puzzle_is_answered(conn, rated):
    _, puzzle_id = ids(conn)
    body = {"today": str(TODAY)}
    hidden = puzzles.load(conn, USER_A, puzzle_id)
    before = [
        rated.get(f"/api/puzzles/{puzzle_id}").json(),
        rated.get("/api/puzzles/next", params=body | {"practice": "obvious"}).json(),
        rated.post(f"/api/puzzles/{puzzle_id}/hint", json=body).json(),
        attempt(rated, puzzle_id, hidden["uci"]),
    ]
    for response in before:
        assert "clarity" not in json.dumps(response) and "obvious" not in json.dumps(response)
    solved = attempt(rated, puzzle_id, best_move(conn, puzzle_id))
    assert solved["answer"]["move"]["clarity"] == "obvious"
    shown = rated.post(f"/api/puzzles/{puzzle_id}/reveal", json=body).json()
    assert shown["answer"]["move"]["clarity"] == "obvious"
