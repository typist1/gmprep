import json
import logging
from collections import Counter
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

import chess
import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from . import chesscom, insights, lichess, openings, puzzles, store
from .config import ConfigError, current_user_id
from .db import connect
from .judging import judge_move
from .live import LiveEngine
from .parse import ParsedGame, SkipGame, parse_pasted, split_pgn
from .sites import Filters, ImportFailed, Notice, PlayerFound, Skipped, check_username

log = logging.getLogger("uvicorn.error")
live = LiveEngine()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await live.close()


app = FastAPI(title="gmPrep", lifespan=lifespan)
app.include_router(insights.router)
app.include_router(openings.router)

FETCHERS = {"chess.com": chesscom.fetch_games, "lichess": lichess.fetch_games}
DATABASE_DOWN = "Could not use the database. Check DATABASE_URL and password in backend/.env."
Color = Literal["white", "black"]
TimeClass = Literal["bullet", "blitz", "rapid", "classical", "daily"]


@app.exception_handler(ConfigError)
def config_error(_: Request, error: ConfigError):
    return JSONResponse({"detail": str(error)}, status_code=500)


@app.exception_handler(psycopg.Error)
def database_error(_: Request, error: psycopg.Error):
    log.error("Database error", exc_info=error)
    return JSONResponse({"detail": DATABASE_DOWN}, status_code=503)


class ImportRequest(BaseModel):
    site: Literal["chess.com", "lichess"]
    username: str
    mode: Literal["dates", "count"]
    since: AwareDatetime | None = None
    until: AwareDatetime | None = None
    count: int | None = Field(None, ge=1, le=5000)
    time_classes: set[TimeClass] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self):
        if self.mode == "count" and self.count is None:
            raise ValueError("Choose how many games to import.")
        if self.mode == "dates":
            if self.since is None or self.until is None:
                raise ValueError("Choose a start and end date.")
            if self.since >= self.until:
                raise ValueError("The start date must be before the end date.")
        if self.site == "chess.com" and self.time_classes == {"classical"}:
            raise ValueError("Chess.com has no classical games.")
        return self

    def filters(self) -> Filters:
        if self.mode == "count":
            return Filters(self.time_classes, count=self.count)
        return Filters(self.time_classes, since=self.since, until=self.until)


def run_import(body: ImportRequest, user_id: UUID) -> Iterator[dict]:
    started = datetime.now(timezone.utc)
    saved = already_had = 0
    skipped: Counter[str] = Counter()

    def update(kind: str, **extra) -> dict:
        counts = {"saved": saved, "already_had": already_had, "skipped": dict(skipped)}
        return {"type": kind, **counts, **extra}

    try:
        username = check_username(body.username)
        with connect() as conn:
            known = store.saved_urls(conn, user_id)
            account_id = None
            for item in FETCHERS[body.site](username, body.filters()):
                match item:
                    case PlayerFound():
                        account_id = store.get_or_create_account(
                            conn, user_id, body.site, username
                        )
                    case Notice(message):
                        yield update("notice", message=message)
                        continue
                    case Skipped(reason):
                        skipped[reason] += 1
                    case ParsedGame():
                        if item.url not in known and store.save_game(
                            conn, user_id, item, item.color, account_id, started
                        ):
                            saved += 1
                        else:
                            already_had += 1
                yield update("progress")
            store.mark_synced(conn, user_id, account_id)
        yield update("done")
    except (ImportFailed, ConfigError) as error:
        yield update("error", message=str(error))
    except psycopg.Error as error:
        log.error("Database error during import", exc_info=error)
        yield update("error", message=DATABASE_DOWN)
    except Exception as error:
        log.error("Import failed", exc_info=error)
        yield update("error", message="Something went wrong during the import.")


@app.post("/api/import")
def import_games(body: ImportRequest):
    user_id = current_user_id()
    lines = (json.dumps(event) + "\n" for event in run_import(body, user_id))
    return StreamingResponse(lines, media_type="application/x-ndjson")


class PgnText(BaseModel):
    pgn: str = Field(min_length=1, max_length=5_000_000)


class PgnChoice(PgnText):
    color: Color


class PgnImport(BaseModel):
    games: list[PgnChoice] = Field(min_length=1, max_length=1000)


def _known(name: str | None) -> str | None:
    return None if name in (None, "", "?") else name


@app.post("/api/pgn/preview")
def preview_pgn(body: PgnText):
    with connect() as conn:
        accounts = store.list_accounts(conn, current_user_id())
    mine = {(account["site"], account["username"]) for account in accounts}
    games = []
    for pasted in split_pgn(body.pgn):
        game = pasted.game
        suggested = None
        if game:
            sides = [
                color
                for color in ("white", "black")
                if (game.source, (getattr(game, color) or "").lower()) in mine
            ]
            suggested = sides[0] if len(sides) == 1 else None
        games.append(
            {
                "pgn": pasted.pgn,
                "white": game.white if game else _known(pasted.headers.get("White")),
                "black": game.black if game else _known(pasted.headers.get("Black")),
                "date_played": game.date_played if game else None,
                "result": game.result if game else None,
                "ply_count": game.ply_count if game else None,
                "error": pasted.error,
                "suggested_color": suggested,
            }
        )
    return {"games": games}


@app.post("/api/pgn/import")
def import_pgn(body: PgnImport):
    user_id = current_user_id()
    saved = already_had = 0
    skipped: Counter[str] = Counter()
    lookups: dict = {}
    started = datetime.now(timezone.utc)
    with connect() as conn:
        for choice in body.games:
            try:
                game = parse_pasted(choice.pgn)
            except SkipGame as reason:
                skipped[str(reason)] += 1
                continue
            if game.source == "chess.com":
                game.url = chesscom.resolve_uuid_link(game, lookups)
            if store.save_game(conn, user_id, game, choice.color, imported_at=started):
                saved += 1
            else:
                already_had += 1
    return {"saved": saved, "already_had": already_had, "skipped": skipped}


@app.get("/api/games")
def games(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    time_class: TimeClass | None = None,
    result: Literal["won", "lost", "draw"] | None = None,
):
    with connect() as conn:
        return store.list_games(conn, current_user_id(), limit, offset, time_class, result)


@app.get("/api/accounts")
def accounts():
    with connect() as conn:
        return store.list_accounts(conn, current_user_id())


@app.get("/api/analysis")
def analysis():
    with connect() as conn:
        return store.analysis_progress(conn, current_user_id())


@app.get("/api/games/{game_id}")
def game(game_id: int):
    with connect() as conn:
        found = store.get_game(conn, current_user_id(), game_id)
    if found is None:
        raise HTTPException(404, "Game not found.")
    return found


@app.post("/api/games/{game_id}/prioritize", status_code=204)
def prioritize(game_id: int):
    with connect() as conn:
        store.raise_priority(conn, current_user_id(), game_id)


class Reviewed(BaseModel):
    reviewed: bool


@app.post("/api/games/{game_id}/reviewed", status_code=204)
def mark_reviewed(game_id: int, body: Reviewed):
    with connect() as conn:
        if not store.set_reviewed(conn, current_user_id(), game_id, body.reviewed):
            raise HTTPException(404, "Game not found.")


UciMove = Annotated[str, Field(pattern="^[a-h][1-8][a-h][1-8][qrbn]?$")]


class TriedMove(BaseModel):
    move: UciMove


@app.post("/api/games/{game_id}/mistakes/{ply}/try")
async def try_move(game_id: int, ply: int, body: TriedMove):
    """Judges a move played instead of a mistake. Nothing is saved."""

    def load():
        with connect() as conn:
            return store.get_mistake(conn, current_user_id(), game_id, ply)

    mistake = await run_in_threadpool(load)
    if mistake is None:
        raise HTTPException(404, "There is no checked mistake here.")
    return await judge_move(live, mistake, body.move)


class Position(BaseModel):
    """Every move from the start of the game, so repetitions count."""

    moves: list[UciMove] = Field(max_length=1000)


async def run_live(board: chess.Board) -> AsyncIterator[str]:
    try:
        async for result in live.evaluate(board):
            yield json.dumps(result) + "\n"
    except ConfigError as error:
        yield json.dumps({"error": str(error)}) + "\n"
    except Exception as error:
        log.error("Live analysis failed", exc_info=error)
        yield json.dumps({"error": "Stockfish stopped working. Try again."}) + "\n"


@app.post("/api/evaluate")
async def evaluate_position(body: Position):
    board = chess.Board()
    try:
        for uci in body.moves:
            board.push_uci(uci)
    except ValueError:
        raise HTTPException(422, "That move isn't legal.") from None
    return StreamingResponse(run_live(board), media_type="application/x-ndjson")


def check_today(today: date) -> date:
    """The user's date can only be a day away from UTC. Anything else would break
    their schedule."""
    if abs(today - datetime.now(timezone.utc).date()) > timedelta(days=1):
        raise HTTPException(422, "Your computer's date looks wrong. Fix it and try again.")
    return today


def load_puzzle(conn: psycopg.Connection, puzzle_id: int) -> dict:
    puzzle = puzzles.load(conn, current_user_id(), puzzle_id)
    if puzzle is None:
        raise HTTPException(404, "Puzzle not found.")
    return puzzle


@app.get("/api/puzzles/next")
def next_puzzle(
    today: date,
    practice: str | None = None,
    time_class: TimeClass | None = None,
    color: Color | None = None,
    since: date | None = None,
    position: str | None = Query(None, max_length=100),
    max_ply: int | None = Query(None, ge=1),
):
    check_today(today)
    only = puzzles.PuzzleFilter(practice, time_class, color, since, position, max_ply)
    if not only.known():
        raise HTTPException(422, "There's no practice set with that name.")
    with connect() as conn:
        picked = puzzles.pick(conn, current_user_id(), today, only)
        puzzle_id = picked.pop("id")
        puzzle = puzzles.question(load_puzzle(conn, puzzle_id)) if puzzle_id else None
    return {**picked, "puzzle": puzzle}


@app.get("/api/puzzles/{puzzle_id}")
def puzzle(puzzle_id: int):
    with connect() as conn:
        return puzzles.question(load_puzzle(conn, puzzle_id))


class PuzzleReveal(BaseModel):
    today: date


class PuzzleTry(PuzzleReveal):
    move: UciMove
    seconds: float | None = Field(None, ge=0)


@app.post("/api/puzzles/{puzzle_id}/try")
async def try_puzzle(puzzle_id: int, body: PuzzleTry):
    """Judges a move and saves the try. The answer is only sent if the move was right."""
    today = check_today(body.today)

    def load():
        with connect() as conn:
            found = load_puzzle(conn, puzzle_id)
            return {**found, "moves_before": puzzles.moves_before(conn, found)}

    found = await run_in_threadpool(load)
    judgement = await judge_move(live, found, body.move)
    correct = judgement["correct"]
    win = judgement["win"] if found["color"] == "white" else 100 - judgement["win"]

    def save():
        with connect() as conn:
            next_due = puzzles.save_try(
                conn, current_user_id(), puzzle_id, body.move, win, correct, body.seconds, today
            )
            return next_due, puzzles.answer(conn, found) if correct else None

    next_due, answer = await run_in_threadpool(save)
    if not correct:
        judgement["reply"] = judgement["reply"][:1]  # the best move can turn up later in it
    return {
        "judgement": judgement,
        "next_due": next_due,
        "answer": answer,
    }


@app.post("/api/puzzles/{puzzle_id}/hint")
def hint_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Says which piece to move. Counts as a miss, like a wrong move."""
    today = check_today(body.today)
    with connect() as conn:
        found = load_puzzle(conn, puzzle_id)
        next_due = puzzles.record(conn, current_user_id(), puzzle_id, False, today)
    return {"next_due": next_due, "square": found["top_moves"][0]["move"][:2]}


@app.post("/api/puzzles/{puzzle_id}/reveal")
def reveal_puzzle(puzzle_id: int, body: PuzzleReveal):
    """Gives the answer. Counts as a miss if the user hadn't answered yet."""
    today = check_today(body.today)
    with connect() as conn:
        found = load_puzzle(conn, puzzle_id)
        next_due = puzzles.record(conn, current_user_id(), puzzle_id, False, today)
        return {"next_due": next_due, "answer": puzzles.answer(conn, found)}
