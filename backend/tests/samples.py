"""Small made-up API responses in the shape each site returns."""

UUID = "1b94ef29-a8e0-11ee-8c7e-6cfe544c0428"


def chesscom(**changes) -> dict:
    data = {
        "url": "https://www.chess.com/game/live/111",
        "uuid": UUID,
        "pgn": '[White "Me"]\n[Black "Rival"]\n[Result "0-1"]\n[ECO "A00"]\n'
        f'[TimeControl "60+1"]\n[Link "https://www.chess.com/game/live/{UUID}"]\n\n'
        "1. f3 {[%clk 0:01:01]} 1... e5 {[%clk 0:00:59.5]} "
        "2. g4 {[%clk 0:00:50]} 2... Qh4# {[%clk 0:00:58]} 0-1\n",
        "time_control": "60+1",
        "end_time": 1704139243,
        "rated": True,
        "time_class": "bullet",
        "rules": "chess",
        "eco": "https://www.chess.com/openings/Barnes-Opening-Kings-Pawn...2.g4-Qh4",
        "white": {"username": "Me", "rating": 1500, "result": "checkmated"},
        "black": {"username": "Rival", "rating": 1510, "result": "win"},
    }
    return data | changes


def lichess(**changes) -> dict:
    data = {
        "id": "abcd1234",
        "rated": False,
        "variant": "standard",
        "speed": "ultraBullet",
        "lastMoveAt": 1704139243000,
        "status": "mate",
        "winner": "black",
        "players": {"white": {"user": {"name": "Me", "id": "me"}, "rating": 1500}, "black": {}},
        "opening": {"eco": "A00", "name": "Barnes Opening"},
        "moves": "f3 e5 g4 Qh4#",
        "clocks": [1503, 1503, 1200, 1450],
        "clock": {"initial": 15, "increment": 0, "totalTime": 15},
        "pgn": '[Result "0-1"]\n[Variant "Standard"]\n\n1. f3 e5 2. g4 Qh4# 0-1\n',
    }
    return data | changes
