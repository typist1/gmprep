"""Turns PGN text into a game and its moves. No network or database here."""

import io
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

import chess
import chess.pgn


class SkipGame(Exception):
    """This game can't be imported. The message is the reason shown to the user."""


@dataclass
class ParsedGame:
    source: str  # chess.com, lichess or pgn
    url: str | None
    white: str | None
    black: str | None
    result: str  # white, black or draw
    pgn: str
    final_fen: str
    moves: list[dict]
    white_rating: int | None = None
    black_rating: int | None = None
    ended: str | None = None
    date_played: datetime | None = None
    base_time: int | None = None
    increment: int | None = None
    time_class: str | None = None
    rated: bool | None = None
    opening_code: str | None = None
    opening_name: str | None = None
    color: str | None = None  # the side the importing user played

    @property
    def ply_count(self) -> int:
        return len(self.moves)


@dataclass
class PastedGame:
    pgn: str
    game: ParsedGame | None = None
    error: str | None = None
    headers: dict = field(default_factory=dict)


RESULTS = {"1-0": "white", "0-1": "black", "1/2-1/2": "draw"}


def side_of(username: str, white: str | None, black: str | None) -> str:
    if (white or "").lower() == username:
        return "white"
    if (black or "").lower() == username:
        return "black"
    raise SkipGame("player not in this game")


def read_single(pgn: str) -> chess.pgn.Game:
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None:
        raise SkipGame("no moves")
    return game


def check_playable(game: chess.pgn.Game) -> None:
    headers = game.headers
    if headers.get("Variant", "Standard").lower() not in ("standard", "chess"):
        if headers["Variant"].lower() == "from position":
            raise SkipGame("custom position")
        raise SkipGame("variant")
    if "FEN" in headers and headers["FEN"] != chess.STARTING_FEN:
        raise SkipGame("custom position")
    if headers.get("SetUp") == "1" and "FEN" not in headers:
        raise SkipGame("custom position")
    if game.errors:
        raise SkipGame("unreadable moves")
    if game.next() is None:
        raise SkipGame("no moves")


def build_moves(
    game: chess.pgn.Game,
    base_time: int | None,
    increment: int | None,
    clocks: list[float] | None = None,
    use_clocks: bool = True,
) -> tuple[list[dict], chess.Board]:
    """`clocks` (seconds, one per ply) overrides the clocks written in the PGN."""
    board = game.board()
    moves = []
    previous = {chess.WHITE: base_time, chess.BLACK: base_time}
    for index, node in enumerate(game.mainline()):
        side = board.turn
        clock = None
        if use_clocks:
            if clocks is not None:
                clock = clocks[index] if index < len(clocks) else None
            else:
                clock = node.clock()
        spent = None
        if clock is not None and previous[side] is not None:
            spent = round(max(0.0, previous[side] - clock + (increment or 0)), 2)
        previous[side] = clock
        moves.append(
            {
                "ply": index + 1,
                "color": "white" if side == chess.WHITE else "black",
                "san": board.san(node.move),
                "uci": node.move.uci(),
                "fen_before": board.fen(),
                "clock_seconds": clock,
                "time_spent": spent,
            }
        )
        board.push(node.move)
    return moves, board


def parse_time_control(text: str | None) -> tuple[int | None, int | None, bool]:
    """Returns (base seconds, increment seconds, is daily)."""
    text = (text or "").strip()
    if re.fullmatch(r"1/\d+", text):
        return None, None, True
    match = re.fullmatch(r"(\d+)(?:\+(\d+))?", text)
    if match:
        return int(match[1]), int(match[2] or 0), False
    return None, None, False


def guess_time_class(base: int | None, increment: int | None, site: str) -> str | None:
    if base is None:
        return None
    estimate = base + 40 * (increment or 0)
    if estimate < 180:
        return "bullet"
    if site == "chess.com":
        return "blitz" if estimate < 600 else "rapid"
    if estimate < 480:
        return "blitz"
    return "rapid" if estimate < 1500 else "classical"


def opening_from_eco_url(url: str | None) -> str | None:
    """.../openings/Closed-Sicilian-Defense...6.exd5-exd5 -> Closed Sicilian Defense"""
    if not url or "/openings/" not in url:
        return None
    slug = url.split("/openings/", 1)[1].split("?")[0]
    slug = re.split(r"\.{3}|-\d+\.", slug)[0]
    return slug.replace("-", " ").strip() or None


CHESSCOM_LINK = re.compile(
    r"chess\.com/(?:analysis/)?(?:game/(live|daily)|(live|daily)/game)/([\w-]+)", re.I
)
# 8 characters is the game id. 12 is the same id plus a private player suffix.
LICHESS_LINK = re.compile(
    r"lichess\.org/(?:game/)?([A-Za-z0-9]{8})(?:[A-Za-z0-9]{4})?(?=$|[/?#])"
)
# The Share window on Chess.com leaves out which kind of game it is.
CHESSCOM_SHORT_LINK = re.compile(r"chess\.com/game/(\d+)(?=$|[/?#])", re.I)
# A clean url that always means one game. Chess.com's API also has links with a UUID.
SURE_LINK = r"^https://(www\.chess\.com/game/(live|daily)/[0-9]+|lichess\.org/[A-Za-z0-9]{8})$"
LICHESS_PAGES = {"analysis", "training"}


def normalize_link(link: str | None, daily: bool = False) -> tuple[str, str] | None:
    """Returns (source, clean url), or None if this isn't a game link."""
    if not link:
        return None
    if match := CHESSCOM_LINK.search(link):
        kind = (match[1] or match[2]).lower()
        return "chess.com", f"https://www.chess.com/game/{kind}/{match[3].lower()}"
    if match := CHESSCOM_SHORT_LINK.search(link):
        return "chess.com", f"https://www.chess.com/game/{'daily' if daily else 'live'}/{match[1]}"
    if (match := LICHESS_LINK.search(link)) and match[1] not in LICHESS_PAGES:
        return "lichess", f"https://lichess.org/{match[1]}"
    return None


def _header(headers, name: str) -> str | None:
    value = headers.get(name, "").strip()
    return None if value in ("", "?", "-") else value


def _rating(headers, name: str) -> int | None:
    value = _header(headers, name)
    return int(value) if value and value.isdecimal() else None


def _date(headers) -> datetime | None:
    pairs = (("EndDate", "EndTime"), ("UTCDate", "UTCTime"), ("Date", None))
    for date_key, time_key in pairs:
        day = _header(headers, date_key)
        if not day:
            continue
        time = (_header(headers, time_key) if time_key else None) or "00:00:00"
        try:
            parsed = datetime.strptime(f"{day} {time}", "%Y.%m.%d %H:%M:%S")
        except ValueError:
            continue
        return parsed.replace(tzinfo=timezone.utc)
    return None


# Checked in order, so the more specific phrases come first.
TERMINATIONS = (
    ("timeout vs insufficient", "timeout vs insufficient material"),
    ("insufficient", "insufficient material"),
    ("checkmate", "checkmate"),
    ("resign", "resigned"),
    ("stalemate", "stalemate"),
    ("repetition", "repetition"),
    ("agreement", "agreement"),
    ("50", "50-move rule"),
    ("abandon", "abandoned"),
    ("on time", "timeout"),
    ("time forfeit", "timeout"),
    ("rules infraction", "rules infraction"),
)


def _ended(headers, board: chess.Board) -> str | None:
    if board.is_checkmate():
        return "checkmate"
    if board.is_stalemate():
        return "stalemate"
    # Player names appear in Chess.com's text ("bob50 won by resignation").
    text = (_header(headers, "Termination") or "").lower()
    for name in ("White", "Black"):
        player = (_header(headers, name) or "").lower()
        if player and text.startswith(player + " "):
            text = text[len(player) :]
    return next((word for phrase, word in TERMINATIONS if phrase in text), None)


def parse_pasted(pgn: str) -> ParsedGame:
    """Builds a game from PGN headers alone. Raises SkipGame if it can't be used."""
    game = read_single(pgn)
    check_playable(game)
    headers = game.headers
    result = RESULTS.get(headers.get("Result", "*"))
    if result is None:
        raise SkipGame("unfinished")

    base, increment, daily = parse_time_control(headers.get("TimeControl"))
    link = normalize_link(headers.get("Link"), daily) or normalize_link(headers.get("Site"), daily)
    if link:
        source, url = link
    else:
        other = _header(headers, "Link")
        is_url = bool(other and re.match(r"https?://", other))
        source, url = "pgn", other if is_url else None

    event = headers.get("Event", "").lower()
    daily = daily or (base is None and "correspondence" in event)
    moves, board = build_moves(game, base, increment, use_clocks=not daily)
    rated = True if event.startswith("rated") else False if event.startswith("casual") else None
    return ParsedGame(
        source=source,
        url=url,
        white=_header(headers, "White"),
        black=_header(headers, "Black"),
        white_rating=_rating(headers, "WhiteElo"),
        black_rating=_rating(headers, "BlackElo"),
        result=result,
        ended=_ended(headers, board),
        date_played=_date(headers),
        base_time=base,
        increment=increment,
        time_class="daily" if daily else guess_time_class(base, increment, source),
        rated=rated,
        opening_code=_header(headers, "ECO"),
        opening_name=_header(headers, "Opening")
        or opening_from_eco_url(headers.get("ECOUrl")),
        pgn=pgn,
        final_fen=board.fen(),
        moves=moves,
    )


def split_pgn(text: str) -> list[PastedGame]:
    """Splits pasted text into games. Bad games carry an error instead of a game."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    handle = io.StringIO(text)
    found = []
    while True:
        start = handle.tell()
        raw = chess.pgn.read_game(handle)
        if raw is None:
            return found
        pasted = PastedGame(pgn=text[start : handle.tell()].strip(), headers=dict(raw.headers))
        try:
            pasted.game = parse_pasted(pasted.pgn)
        except SkipGame as reason:
            pasted.error = str(reason)
        found.append(pasted)
