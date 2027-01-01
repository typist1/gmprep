import os
import shutil
import signal
import subprocess
import sys
import time

import psycopg
import pytest

from app import db, worker
from app.analysis import jobs
from app.features import games
from app.features.importing import saving
from app.sites import chesscom

from . import samples
from .conftest import USER_A, USER_B
from .test_evaluation import FakeEngine, played

DEPTHS = (12, 3)


@pytest.fixture
def engine():
    return FakeEngine()


def add_game(conn, number=1, **changes):
    url = f"https://www.chess.com/game/live/{number}"
    game = chesscom.to_game(samples.chesscom(url=url, **changes), "me")
    saving.save_game(conn, USER_A, game, "white")
    return conn.execute("select id from public.games where url = %s", (url,)).fetchone()["id"]


def get(conn, game_id):
    return conn.execute("select * from public.games where id = %s", (game_id,)).fetchone()


def run_next(conn, engine, depths=DEPTHS):
    worker.process(conn, engine, jobs.claim_next(conn), depths)


def test_first_pass(conn, engine):
    game_id = add_game(conn)
    assert games.analysis_progress(conn, USER_A) == {
        "pending": 1, "analyzed": 0, "checked": 0, "failed": 0,
        "moves_total": 4, "moves_done": 0, "working": False,
    }
    worker.process(conn, engine, jobs.claim_next(conn), DEPTHS)
    game = get(conn, game_id)
    assert (game["status"], game["claimed_at"], game["first_depth"]) == ("first", None, 12)
    assert game["stockfish_version"] == "Fake 1" and game["white_accuracy"] is not None
    moves = conn.execute("select * from public.moves order by ply").fetchall()
    assert all(m["label"] and m["phase"] and m["best_move"] for m in moves)
    assert (moves[-1]["mate_after"], moves[-1]["cp_after"]) == (0, None)
    progress = games.analysis_progress(conn, USER_A)
    assert (progress["analyzed"], progress["moves_done"]) == (1, 4)


def test_order_and_claims(conn):
    old = add_game(conn, 1, end_time=1_700_000_000)
    new = add_game(conn, 2, end_time=1_710_000_000)
    urgent = add_game(conn, 3, end_time=1_690_000_000)
    conn.execute("update public.games set priority = 5 where id = %s", (urgent,))
    assert [jobs.claim_next(conn)["id"] for _ in range(3)] == [urgent, new, old]
    assert jobs.claim_next(conn) is None
    conn.execute(
        "update public.games set claimed_at = now() - interval '11 minutes' where id = %s", (old,)
    )
    assert jobs.claim_next(conn)["id"] == old


def test_a_game_gets_both_passes_before_older_ones(conn, engine):
    old, older = (add_game(conn, n, end_time=1_700_000_000 - n) for n in (1, 2))
    run_next(conn, engine)
    assert (get(conn, old)["status"], get(conn, older)["status"]) == ("first", "pending")
    new = add_game(conn, 3, end_time=1_710_000_000)  # played while the old ones wait
    run_next(conn, engine), run_next(conn, engine)
    assert get(conn, new)["status"] == "second"
    conn.execute("update public.games set priority = 1 where id = %s", (older,))  # opened
    run_next(conn, engine), run_next(conn, engine)
    assert (get(conn, older)["status"], get(conn, old)["status"]) == ("second", "first")


def test_two_workers_never_share_a_game(conn):
    add_game(conn, 1), add_game(conn, 2)
    with db.connect() as other, conn.transaction():
        first = jobs.claim_next(conn)  # still uncommitted
        second = jobs.claim_next(other)
    assert first["id"] != second["id"]


def test_lost_claim_saves_nothing(conn, engine):
    game_id = add_game(conn)
    game = jobs.claim_next(conn)
    conn.execute("update public.games set claimed_at = now() + interval '1 second'")
    worker.process(conn, engine, game, DEPTHS)
    assert get(conn, game_id)["status"] == "pending"
    row = conn.execute("select count(cp_after) as n from public.moves").fetchone()
    assert row["n"] == 0


def test_one_bad_game_does_not_stop_the_rest(conn, engine):
    good, bad = add_game(conn, 1), add_game(conn, 2)
    conn.execute("update public.moves set uci = 'a1a8' where game_id = %s and ply = 2", (bad,))
    while game := jobs.claim_next(conn):
        worker.process(conn, engine, game, DEPTHS)
    assert get(conn, good)["status"] == "second"
    assert get(conn, bad)["status"] == "failed" and get(conn, bad)["error"]


def test_stopping_keeps_progress(conn, engine, monkeypatch):
    game_id = add_game(conn)
    real = worker.analyze_game

    def interrupted(engine, moves, depth, save):
        def save_then_stop(batch):
            save(batch)
            raise KeyboardInterrupt

        return real(engine, moves, depth, save_then_stop, batch_size=2)

    monkeypatch.setattr(worker, "analyze_game", interrupted)
    with pytest.raises(KeyboardInterrupt):
        worker.process(conn, engine, jobs.claim_next(conn), DEPTHS)
    assert get(conn, game_id)["claimed_at"] is None
    assert games.analysis_progress(conn, USER_A)["moves_done"] == 2

    monkeypatch.setattr(worker, "analyze_game", real)
    worker.process(conn, engine, jobs.claim_next(conn), DEPTHS)
    assert get(conn, game_id)["status"] == "first"


def test_lost_connection_does_not_fail_the_game(conn, engine, monkeypatch):
    game_id = add_game(conn)

    def drop(*_):
        raise psycopg.OperationalError("gone")

    monkeypatch.setattr(jobs, "save_evals", drop)
    with pytest.raises(psycopg.OperationalError):
        worker.process(conn, engine, jobs.claim_next(conn), DEPTHS)
    assert get(conn, game_id)["status"] == "pending"


# --- Pass 2. In the sample game White plays 1. f3 e5 2. g4 and gets mated. ---

AFTER_F3, AFTER_E5, AFTER_G4 = (
    played(*["f2f3", "e7e5", "g2g4"][:n]).fen() for n in (1, 2, 3)
)
# White's side: f3 loses a lot, e5 gives most of it back, g4 loses it again.
BAD_MOVES = {AFTER_F3: -300, AFTER_E5: 0, AFTER_G4: -300}


def mistakes(conn):
    return conn.execute(
        "select mi.*, m.ply, m.color, m.label, m.cp_after from public.mistakes mi"
        " join public.moves m on m.id = mi.move_id order by m.ply"
    ).fetchall()


def test_second_pass_checks_only_the_users_moves(conn):
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    game_id = add_game(conn)
    run_next(conn, engine)
    accuracy = get(conn, game_id)["white_accuracy"]
    run_next(conn, engine)
    rows = mistakes(conn)
    assert [(r["ply"], r["color"], r["label"]) for r in rows] == [
        (1, "white", "blunder"), (3, "white", "blunder"),
    ]
    assert all(r["is_puzzle"] and len(r["top_moves"]) == 2 for r in rows)
    game = get(conn, game_id)
    assert (game["status"], game["second_depth"], game["claimed_at"]) == ("second", 3, None)
    assert game["white_accuracy"] == accuracy
    assert jobs.claim_next(conn) is None
    assert games.analysis_progress(conn, USER_A)["checked"] == 1
    listed = games.list_games(conn, USER_A, 50, 0)
    assert (listed["games"][0]["blunders"], listed["games"][0]["mistakes"]) == (2, 0)


def test_move_that_turns_out_fine_gets_no_row(conn, engine):
    game_id = add_game(conn)
    run_next(conn, FakeEngine(cp=0, scores=BAD_MOVES))
    run_next(conn, engine)  # now sees every position as equal
    assert mistakes(conn) == [] and get(conn, game_id)["status"] == "second"
    labels = conn.execute("select distinct label from public.moves where color = 'white'")
    assert labels.fetchall() == [{"label": "good"}]


def test_rerun_keeps_puzzle_history(conn, engine):
    bad = FakeEngine(cp=0, scores=BAD_MOVES)
    game_id = add_game(conn)
    run_next(conn, bad), run_next(conn, bad)
    before = mistakes(conn)
    for row in before:
        conn.execute(
            "insert into public.puzzle_progress (user_id, mistake_id, next_due)"
            " values (%s, %s, now())", (USER_A, row["id"]))
        conn.execute(
            "insert into public.attempts (user_id, mistake_id, move_tried, correct)"
            " values (%s, %s, 'e2e4', true)", (USER_A, row["id"]))

    def rerun(engine, depth):
        conn.execute("update public.games set status = 'first' where id = %s", (game_id,))
        run_next(conn, engine, (12, depth))
        return mistakes(conn)

    engine.asked.clear()
    assert rerun(engine, 3) == before and engine.asked == []  # same depth: nothing to redo
    after = rerun(engine, 5)
    assert [r["id"] for r in after] == [r["id"] for r in before]
    assert [(r["label"], r["is_puzzle"]) for r in after] == [("good", False)] * 2
    again = rerun(bad, 6)  # a move that became fine is still looked at next time
    assert all(r["is_puzzle"] for r in again)
    for table in ("puzzle_progress", "attempts"):
        assert conn.execute(f"select count(*) as n from public.{table}").fetchone()["n"] == 2


def test_second_pass_stops_and_continues(conn, monkeypatch):
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    game_id = add_game(conn)
    run_next(conn, engine)
    real, calls = worker.examine_move, []

    def stop_on_second(*args):
        calls.append(args)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return real(*args)

    monkeypatch.setattr(worker, "examine_move", stop_on_second)
    with pytest.raises(KeyboardInterrupt):
        run_next(conn, engine)
    assert [r["ply"] for r in mistakes(conn)] == [1]
    assert (get(conn, game_id)["status"], get(conn, game_id)["claimed_at"]) == ("first", None)
    run_next(conn, engine)
    assert len(calls) == 3  # the first move wasn't repeated
    assert [r["ply"] for r in mistakes(conn)] == [1, 3]


def test_opponent_joining_midway(conn, monkeypatch):
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    game_id = add_game(conn)
    run_next(conn, engine)
    real = worker.examine_move

    def join_then_examine(*args):
        game = chesscom.to_game(
            samples.chesscom(url="https://www.chess.com/game/live/1"), "rival"
        )
        saving.save_game(conn, USER_B, game, "black")
        return real(*args)

    monkeypatch.setattr(worker, "examine_move", join_then_examine)
    run_next(conn, engine)
    assert get(conn, game_id)["status"] == "first"
    run_next(conn, engine)
    assert get(conn, game_id)["status"] == "second"
    assert {r["color"] for r in mistakes(conn)} == {"white", "black"}
    # Each user only sees counts for their own side.
    assert games.list_games(conn, USER_A, 50, 0)["games"][0]["blunders"] == 2
    assert games.list_games(conn, USER_B, 50, 0)["games"][0]["blunders"] == 1


def test_lost_claim_in_second_pass(conn):
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    game_id = add_game(conn)
    run_next(conn, engine)
    game = jobs.claim_next(conn)
    conn.execute("update public.games set claimed_at = now() + interval '1 second'")
    worker.process(conn, engine, game, DEPTHS)
    assert mistakes(conn) == [] and get(conn, game_id)["status"] == "first"


@pytest.fixture
def real_worker(conn):
    """Starts `python -m app.worker` with two processes and real Stockfish."""
    if not shutil.which("stockfish"):
        pytest.skip("Stockfish is not installed")
    started = []

    def start(depth):
        env = {**os.environ, "WORKERS": "2", "FIRST_DEPTH": depth, "SECOND_DEPTH": depth}
        started.append(subprocess.Popen(
            [sys.executable, "-m", "app.worker"],
            env=env, stderr=subprocess.PIPE, text=True, start_new_session=True,
        ))
        return started[0]

    yield start
    for process in started:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)


def wait_until(check):
    deadline = time.monotonic() + 30
    while not check():
        assert time.monotonic() < deadline, "The workers took too long"
        time.sleep(0.1)


def claimed(conn):
    return conn.execute("select count(claimed_at) as n from public.games").fetchone()["n"]


def test_real_workers_finish_the_queue(conn, real_worker):
    for number in range(4):
        add_game(conn, number)
    real_worker("6")
    wait_until(lambda: games.analysis_progress(conn, USER_A)["checked"] == 4)


@pytest.mark.parametrize("ctrl_c", [True, False])  # Ctrl-C reaches every process at once
def test_stopping_real_workers_midway(conn, real_worker, ctrl_c):
    for number in range(4):
        add_game(conn, number)
    process = real_worker("40")  # too deep to finish
    wait_until(lambda: claimed(conn) == 2)
    if ctrl_c:
        os.killpg(process.pid, signal.SIGINT)
    else:
        process.terminate()
    _, output = process.communicate(timeout=20)
    assert process.returncode == 0 and "Traceback" not in output, output
    assert claimed(conn) == 0
