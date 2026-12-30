from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import puzzles
from app.features.importing import saving
from app.sites import chesscom

from . import samples
from .conftest import USER_A, USER_B
from .test_evaluation import FakeEngine
from .test_worker import BAD_MOVES, add_game, run_next


@pytest.fixture
def game_id(conn):
    return add_game(conn)  # 1. f3 e5 2. g4 Qh4#


@pytest.fixture
def client(game_id):
    return TestClient(main.app)


def write(client, game_id, ply, text="", line=(), status=204):
    response = client.post(f"/api/games/{game_id}/notes/{ply}", json={"text": text, "line": [*line]})
    assert response.status_code == status, response.text


def read(client, game_id):
    notes = client.get(f"/api/games/{game_id}/notes").json()
    return {note["ply"]: (note["text"], note["line"]) for note in notes}


def test_writing_changing_and_deleting(client, game_id):
    assert read(client, game_id) == {}
    write(client, game_id, 0, "Lost in four moves")
    write(client, game_id, 1, "  <b>Too fast</b>\nagain \n")
    write(client, game_id, 1, "Opens the king", ["e2e4", "e7e5"])
    assert read(client, game_id) == {
        0: ("Lost in four moves", []),
        1: ("Opens the king", ["e2e4", "e7e5"]),
    }
    write(client, game_id, 1, " \n ", ["e2e4"])  # a line can be kept without words
    assert read(client, game_id)[1] == ("", ["e2e4"])
    write(client, game_id, 1, " \n ")
    write(client, game_id, 1)  # deleting twice is fine
    assert list(read(client, game_id)) == [0]


def test_text_is_kept_as_typed(client, game_id):
    for text in ["<script>alert(1)</script> & 'x'", "one\n\n  two", "Größe ♞ 🐴", "x" * 500]:
        write(client, game_id, 1, text)
        assert read(client, game_id)[1][0] == text
    write(client, game_id, 1, "a\x00b")
    assert read(client, game_id)[1][0] == "ab"
    write(client, game_id, 1, "x" * 501, status=422)
    assert read(client, game_id)[1][0] == "ab"


def test_a_line_starts_before_the_move(client, game_id):
    write(client, game_id, 3, line=["g2g4", "d8h4"])  # the move itself, then the reply
    write(client, game_id, 3, line=["g1h3"])
    write(client, game_id, 3, line=["d8h4"], status=422)  # Black's move, but White's turn
    write(client, game_id, 3, line=["g1h3", "g1h3"], status=422)
    write(client, game_id, 0, line=["e2e4"], status=422)  # the whole game has no move
    write(client, game_id, 1, line=["g1f3", "g8f6", "f3g1", "f6g8"] * 16, status=422)
    assert read(client, game_id) == {3: ("", ["g1h3"])}


def test_only_moves_of_the_game(client, game_id):
    write(client, game_id, 4, "The last move")
    for ply in (5, -1):
        write(client, game_id, ply, "Nowhere", status=404)
    write(client, game_id + 1, 1, "Another game", status=404)


def test_notes_are_private_in_a_shared_game(conn, client, game_id, monkeypatch):
    write(client, game_id, 1, "Mine")
    monkeypatch.setenv("user_id", USER_B)
    write(client, game_id, 1, "Not their game yet", status=404)
    rival = chesscom.to_game(samples.chesscom(url="https://www.chess.com/game/live/1"), "rival")
    saving.save_game(conn, USER_B, rival, "black")
    assert read(client, game_id) == {} and client.get("/api/notes").json() == []
    write(client, game_id, 1, "Theirs")
    write(client, game_id, 1)
    monkeypatch.setenv("user_id", USER_A)
    assert read(client, game_id) == {1: ("Mine", [])}


def test_the_list_has_the_newest_first(conn, client, game_id):
    other = add_game(conn, 2)
    write(client, game_id, 0, "Whole game")
    write(client, game_id, 3, "First")
    write(client, other, 2, "Second")
    write(client, game_id, 3, "First")  # nothing new
    order = [(note["game_id"], note["ply"], note["san"]) for note in client.get("/api/notes").json()]
    assert order == [(other, 2, "e5"), (game_id, 3, "g4"), (game_id, 0, None)]
    write(client, game_id, 0, "Whole game, again")
    assert client.get("/api/notes").json()[0]["text"] == "Whole game, again"


def test_notes_outlive_their_mistake(conn, client, game_id):
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    run_next(conn, engine), run_next(conn, engine)
    write(client, game_id, 1, "Why I did it")
    assert conn.execute("delete from public.mistakes returning id").fetchall()
    assert read(client, game_id)[1][0] == "Why I did it"


def test_a_question_never_leads_to_the_note(conn, client, game_id):
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    run_next(conn, engine), run_next(conn, engine)
    write(client, game_id, 1, "Secret")
    write(client, game_id, 3, "Secret")
    today = str(datetime.now(timezone.utc).date())
    question = client.get("/api/puzzles/next", params={"today": today})
    assert question.json()["puzzle"] and "Secret" not in question.text
    # The page needs these to ask for the note, so it can't until it has the answer.
    assert not {"game_id", "ply", "note"} & set(puzzles.QUESTION)
