import chess
import chess.engine
import pytest

from app.analysis.engine import (
    Evaluation,
    analyze_game,
    evaluate,
    examine_move,
    is_puzzle,
    move_values,
)
from app.analysis.evaluation import game_accuracy, label_for, move_phases, white_win, win_from_cp

FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]


def rows(moves, **changes):
    empty = dict.fromkeys(("cp_before", "mate_before", "cp_after", "mate_after"))
    return [{"id": i, "uci": uci, **empty, **changes} for i, uci in enumerate(moves, 1)]


class FakeSearch(list):
    """What `engine.analysis` returns: updates to loop over, then the final lines."""

    multipv = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class FakeEngine:
    """Gives every position the same score (from White's side) unless `scores` says
    otherwise for its FEN. Always likes the first legal moves best."""

    id = {"name": "Fake 1"}

    def __init__(self, cp=20, scores=None):
        self.cp, self.scores, self.asked = cp, scores or {}, []

    def _score(self, board):
        cp = self.scores.get(board.fen(), self.cp)
        return chess.engine.PovScore(chess.engine.Cp(cp), chess.WHITE)

    def analyse(self, board, limit, game=None):
        self.asked.append(board.fen())
        return {"score": self._score(board), "pv": [next(iter(board.legal_moves))]}

    def analysis(self, board, limit, multipv=1, game=None):
        self.asked.append(board.fen())
        lines = []
        for rank, first in enumerate(list(board.legal_moves)[:multipv], 1):
            line, after = [first], board.copy()
            after.push(first)
            while len(line) < 9 and any(after.legal_moves):
                line.append(next(iter(after.legal_moves)))
                after.push(line[-1])
            lines.append({"multipv": rank, "score": self._score(board), "pv": line})
        search = FakeSearch(
            {**line, "depth": depth} for depth in range(1, limit.depth + 1) for line in lines
        )
        search.append({"depth": 99, "score": lines[0]["score"], "lowerbound": True})
        search.multipv = lines
        return search


def test_win_percent():
    assert win_from_cp(0) == 50
    assert win_from_cp(100) == pytest.approx(59.1, abs=0.05)
    assert win_from_cp(-100) == pytest.approx(40.9, abs=0.05)
    assert white_win(None, 3, True) == 100 and white_win(None, -3, True) == 0
    # mate = 0: whoever is to move has been checkmated
    assert white_win(None, 0, white_to_move=True) == 0
    assert white_win(None, 0, white_to_move=False) == 100


@pytest.mark.parametrize(
    ("lost", "label"),
    [(0, "good"), (4.99, "good"), (5, "inaccuracy"), (10, "mistake"), (15, "blunder")],
)
def test_labels(lost, label):
    assert label_for(lost) == label


def test_move_values_use_the_movers_side():
    even, white_up = Evaluation(0, None, "e2e4"), Evaluation(300, None, None)
    black = move_values(even, white_up, white_moved=False)
    assert black["win_before"] == 50 and black["win_after"] < 26 and black["label"] == "blunder"
    white = move_values(even, white_up, white_moved=True)
    assert white["win_lost"] == 0 and white["label"] == "good"
    assert (white["cp_after"], black["cp_after"]) == (300, 300)


def test_delivering_mate_is_not_a_mistake():
    mate = Evaluation(None, 0, None)
    for white_moved, ahead in ((True, 500), (False, -500)):
        values = move_values(Evaluation(ahead, None, None), mate, white_moved)
        assert values["win_after"] == 100 and values["label"] == "good"


def test_finished_positions_skip_the_engine():
    board = chess.Board()
    for uci in FOOLS_MATE:
        board.push_uci(uci)
    assert evaluate(None, board, 10, None) == Evaluation(None, 0, None)
    stalemate = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert evaluate(None, stalemate, 10, None) == Evaluation(0, None, None)


def test_each_position_is_evaluated_once():
    engine, saved = FakeEngine(), []
    analyze_game(engine, rows(FOOLS_MATE), 10, saved.append, batch_size=3)
    assert len(engine.asked) == 4  # five positions, and the last is checkmate
    assert [len(batch) for batch in saved] == [3, 1]
    last = saved[1][0]
    assert (last["id"], last["mate_after"], last["cp_after"]) == (4, 0, None)


def test_continues_from_first_unanalyzed_move():
    moves = rows(FOOLS_MATE)
    for move in moves[:2]:
        move["cp_before"] = move["cp_after"] = 55
    engine, saved = FakeEngine(), []
    analyze_game(engine, moves, 10, lambda batch: saved.extend(batch))
    assert [row["id"] for row in saved] == [3, 4]
    assert saved[0]["cp_before"] == 55  # kept from the earlier run
    assert saved[0]["best_move"]


def test_fully_saved_game_needs_no_engine():
    moves = rows(["e2e4", "e7e5"], cp_before=20, cp_after=20)
    assert analyze_game(None, moves, 10, None) == (100, 100)


def test_accuracy():
    assert game_accuracy([50, 50, 50]) == (100, 100)
    white, black = game_accuracy([50, 20, 20, 20, 20])
    assert white < 80 and black == 100
    assert game_accuracy([50, 50])[1] is None  # Black never moved


def test_phases():
    boards = [chess.Board()]
    assert move_phases([*boards, chess.Board()]) == ["opening"]
    middle = chess.Board("r1bqk2r/ppp2ppp/8/8/8/8/PPP2PPP/R1BQK2R w - - 0 1")
    end = chess.Board("4k3/ppp2ppp/8/8/8/8/PPP2PPP/R3K3 w - - 0 1")
    assert move_phases([*boards, middle, end, end]) == ["opening", "middlegame", "endgame"]


def played(*moves):
    board = chess.Board()
    for uci in moves:
        board.push_uci(uci)
    return board


@pytest.mark.parametrize(
    ("before", "move", "after_cp"),
    [(played(), "g2g4", -300), (played("e2e4"), "f7f6", 300)],
)
def test_examine_move(before, move, after_cp):
    after = before.copy()
    after.push_uci(move)
    engine = FakeEngine(cp=0, scores={after.fen(): after_cp})
    values, mistake = examine_move(engine, before, move, 3)
    assert values["cp_before"] == 0 and values["cp_after"] == after_cp  # White's side
    assert values["win_before"] == 50 and values["win_after"] < 26  # the mover's side
    assert values["label"] == "blunder" and mistake["is_puzzle"]
    assert values["best_move"] == mistake["top_moves"][0]["move"]

    assert len(mistake["top_moves"]) == 2
    for top in mistake["top_moves"]:
        assert set(top) == {"move", "cp", "mate", "win", "line"}
        assert top["line"][0] == top["move"] and len(top["line"]) == 6
        board = before.copy()
        for uci in top["line"]:
            board.push_uci(uci)  # raises if illegal
    assert len(mistake["punishing_line"]) == 6
    assert chess.Move.from_uci(mistake["punishing_line"][0]) in after.legal_moves

    depths = mistake["eval_by_depth"]
    assert list(depths["before"]) == list(depths["after"]) == ["1", "2", "3"]  # no bounds
    assert depths["after"]["3"]["cp"] == after_cp and depths["after"]["3"]["win"] < 26


def test_best_move_is_never_a_mistake():
    before = played()
    best = next(iter(before.legal_moves)).uci()
    after = played(best)
    values, mistake = examine_move(
        FakeEngine(cp=0, scores={after.fen(): -300}), before, best, 3
    )
    assert (values["label"], values["win_lost"], values["best_move"]) == ("good", 0, best)
    assert values["cp_before"] == values["cp_after"] == -300
    assert not mistake["is_puzzle"]


def test_stalemating_has_no_punishing_line():
    before = chess.Board("7k/8/5QK1/8/8/8/8/8 w - - 0 1")
    values, mistake = examine_move(FakeEngine(cp=900), before, "f6f7", 3)
    assert values["cp_after"] == 0 and values["label"] == "blunder"
    assert mistake["punishing_line"] == [] and mistake["eval_by_depth"]["after"] == {}


@pytest.mark.parametrize(
    ("label", "before", "after", "expected"),
    [
        ("mistake", 60, 45, True),
        ("blunder", 60, 30, True),
        ("inaccuracy", 60, 54, False),
        ("mistake", 10, 0, False),  # already lost
        ("mistake", 10.1, 0, True),
        ("mistake", 100, 90, False),  # still winning
        ("mistake", 100, 89.9, True),
    ],
)
def test_is_puzzle(label, before, after, expected):
    assert is_puzzle({"label": label, "win_before": before, "win_after": after}) is expected
