import chess
import pytest

from app.sites import chesscom, lichess
from app.sites.parse import (
    SkipGame,
    guess_time_class,
    normalize_link,
    opening_from_eco_url,
    parse_pasted,
    parse_time_control,
    split_pgn,
)

from . import samples

MATE = "1. f3 e5 2. g4 Qh4# 0-1"


def test_chesscom_game():
    game = chesscom.to_game(samples.chesscom(), "me")
    assert (game.color, game.result, game.ended) == ("white", "black", "checkmate")
    assert (game.base_time, game.increment, game.time_class) == (60, 1, "bullet")
    assert game.opening_name == "Barnes Opening Kings Pawn"
    assert game.ply_count == 4
    assert [m["uci"] for m in game.moves] == ["f2f3", "e7e5", "g2g4", "d8h4"]
    assert game.moves[0]["fen_before"] == chess.STARTING_FEN
    assert game.final_fen.startswith("rnb1kbnr/pppp1ppp/8/4p3/6Pq/")
    # previous own clock - current + increment, starting from base_time
    assert [m["time_spent"] for m in game.moves] == [0, 1.5, 12, 2.5]


def test_chesscom_draw():
    data = samples.chesscom()
    data["white"]["result"] = data["black"]["result"] = "timevsinsufficient"
    game = chesscom.to_game(data, "rival")
    assert (game.color, game.result) == ("black", "draw")
    assert game.ended == "timeout vs insufficient material"


def test_daily_has_no_clocks():
    data = samples.chesscom(time_control="1/259200", time_class="daily")
    game = chesscom.to_game(data, "me")
    assert game.base_time is None and game.increment is None
    assert all(m["clock_seconds"] is None and m["time_spent"] is None for m in game.moves)


def test_missing_clocks():
    data = samples.chesscom(pgn=f'[Result "0-1"]\n\n{MATE}')
    assert all(m["time_spent"] is None for m in chesscom.to_game(data, "me").moves)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"rules": "chess960"}, "variant"),
        ({"pgn": None}, "no moves"),
        ({"pgn": '[Result "1-0"]\n\n1-0'}, "no moves"),
        ({"pgn": '[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"]\n\n1. e4 *'}, "custom position"),
    ],
)
def test_chesscom_skips(changes, reason):
    with pytest.raises(SkipGame, match=reason):
        chesscom.to_game(samples.chesscom(**changes), "me")


def test_username_in_neither_side():
    with pytest.raises(SkipGame, match="player not in this game"):
        chesscom.to_game(samples.chesscom(), "someone")


def test_lichess_game():
    game = lichess.to_game(samples.lichess(), "me")
    assert game.url == "https://lichess.org/abcd1234"
    assert (game.color, game.result, game.ended) == ("white", "black", "checkmate")
    assert (game.time_class, game.rated, game.black) == ("bullet", False, None)
    assert [m["clock_seconds"] for m in game.moves] == [15.03, 15.03, 12.0, 14.5]
    assert [m["time_spent"] for m in game.moves] == [0, 0, 3.03, 0.53]


def test_lichess_correspondence_is_daily():
    data = samples.lichess(speed="correspondence", clock=None, clocks=None, winner=None)
    del data["winner"]
    game = lichess.to_game(data | {"status": "draw"}, "me")
    assert (game.time_class, game.base_time, game.result) == ("daily", None, "draw")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"variant": "atomic"}, "variant"),
        ({"variant": "fromPosition"}, "custom position"),
        ({"status": "aborted"}, "unfinished"),
        ({"moves": ""}, "no moves"),
    ],
)
def test_lichess_skips(changes, reason):
    with pytest.raises(SkipGame, match=reason):
        lichess.to_game(samples.lichess(**changes), "me")


@pytest.mark.parametrize(
    ("link", "clean"),
    [
        ("https://lichess.org/abcd1234/black#12", "https://lichess.org/abcd1234"),
        ("https://lichess.org/game/abcd1234", "https://lichess.org/abcd1234"),
        ("https://lichess.org/abcd1234wxyz", "https://lichess.org/abcd1234"),
        ("https://www.chess.com/game/live/12?move=3", "https://www.chess.com/game/live/12"),
        ("https://www.chess.com/live/game/12", "https://www.chess.com/game/live/12"),
        ("https://www.chess.com/game/12", "https://www.chess.com/game/live/12"),
        ("https://www.chess.com/game/12?move=3", "https://www.chess.com/game/live/12"),
        ("https://lichess.org/analysis/standard", None),
        ("https://lichess.org/study/abcd1234/wxyz5678", None),
        ("Chess.com", None),
        (None, None),
    ],
)
def test_links(link, clean):
    found = normalize_link(link)
    assert (found[1] if found else None) == clean


def test_time_controls():
    assert parse_time_control("180+2") == (180, 2, False)
    assert parse_time_control("600") == (600, 0, False)
    assert parse_time_control("1/86400") == (None, None, True)
    assert parse_time_control("40/7200:3600") == (None, None, False)
    assert guess_time_class(300, 5, "chess.com") == "blitz"
    assert guess_time_class(300, 5, "lichess") == "rapid"
    assert guess_time_class(1800, 0, "lichess") == "classical"
    assert guess_time_class(1800, 0, "chess.com") == "rapid"
    assert guess_time_class(None, None, "pgn") is None


def test_opening_names():
    base = "https://www.chess.com/openings/"
    assert opening_from_eco_url(base + "Italian-Game-3...Bc5-4.O-O") == "Italian Game"
    assert opening_from_eco_url(base + "Sicilian-Defense-2.Nf3-d6") == "Sicilian Defense"
    assert opening_from_eco_url(None) is None


def test_pasted_missing_headers():
    game = parse_pasted(f'[Result "0-1"]\n\n{MATE}')
    assert (game.source, game.url, game.white, game.date_played) == ("pgn", None, None, None)
    assert (game.time_class, game.rated, game.ended) == (None, None, "checkmate")


def test_player_name_does_not_change_ending():
    pgn = '[White "resign50"]\n[Result "1-0"]\n[Termination "resign50 won on time"]\n\n1. e4 1-0'
    assert parse_pasted(pgn).ended == "timeout"


def test_split_keeps_good_games():
    text = "\ufeff" + "\r\n\r\n".join(
        [
            f'[White "A"]\r\n[Result "0-1"]\r\n\r\n{MATE}',
            '[White "B"]\r\n[Result "1-0"]\r\n\r\n1. e4 Ke2 1-0',
            '[White "C"]\r\n[Result "*"]\r\n\r\n1. e4 *',
            f'[White "D"]\r\n[Result "0-1"]\r\n\r\n{MATE}',
        ]
    )
    games = split_pgn(text)
    assert [g.headers["White"] for g in games] == ["A", "B", "C", "D"]
    assert [g.error for g in games] == [None, "unreadable moves", "unfinished", None]
    assert games[3].pgn.startswith('[White "D"]')


def test_text_that_is_not_pgn():
    assert all(game.error for game in split_pgn("hello there"))
    assert split_pgn("  \n ") == []
