"""Is it safe? Moves the user played, half of which allowed a tactic. They say which ones,
and show how the opponent punishes them.

Nothing here touches the puzzle schedule. The reasons are in docs/features/spotting.md.
"""

import random
from functools import lru_cache
from uuid import UUID

import chess
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from psycopg import Connection
from pydantic import BaseModel

from ..analysis import motifs
from ..analysis.judging import judge_move
from ..config import current_user_id
from ..db import connect
from ..shared import UciMove, live
from .puzzles import moves_before

router = APIRouter()

SIZE = 10  # moves in one round
UNSAFE = (4, 5, 6)  # how many of them, so counting doesn't give the last ones away
SAMPLE = 600  # safe moves to choose from, enough to find similar ones

# Win % points. Moves that lost less aren't asked, and a reply has to cost this much to count.
COSTS = 10  # a mistake
LOST = 20  # below that nearly every move left is an unsafe one, so it would be known

FOUND = """
select m.id, g.id as game_id, g.white, g.black, g.white_rating, g.black_rating, g.time_class,
  g.date_played, m.ply, m.color, m.san, m.uci, m.fen_before, m.phase, m.label, m.win_before,
  m.win_after, m.win_lost, m.cp_after, m.mate_after, mi.id as mistake_id, mi.top_moves,
  mi.punishing_line, before.uci as last_move, before.fen_before as fen_earlier,
  after.best_move as best_reply
from public.user_games ug
join public.games g on g.id = ug.game_id
join public.moves m on m.game_id = g.id and m.color = ug.color
join public.moves before on before.game_id = g.id and before.ply = m.ply - 1
left join public.moves after on after.game_id = g.id and after.ply = m.ply + 1
left join public.mistakes mi on mi.move_id = m.id
where ug.user_id = %(user_id)s and g.status in ('first', 'second') and m.label is not null
"""
NOT_TRIED = """ and not exists (select 1 from public.spot_tries t
  where t.move_id = m.id and t.user_id = ug.user_id)"""

# Moves whose puzzle was tried are left out: its answer already showed the punishment.
ALLOWED = f"""{FOUND} {NOT_TRIED} and mi.id = any(%(ids)s) and m.win_lost >= {COSTS}
  and m.win_before > {LOST} and m.win_after < 90
  and not exists (select 1 from public.puzzle_progress pp
    where pp.mistake_id = mi.id and pp.user_id = ug.user_id)
"""

# Before move 6 it's mostly theory. is_safe() checks the rest.
FINE = f"""{FOUND} {NOT_TRIED} and m.label = 'good' and m.win_lost < 2 and m.ply > 10
  and m.win_before > {LOST} and m.win_after < 90 and m.cp_after is not null
  and after.best_move is not null
order by random() limit {SAMPLE}
"""

# Safe to send before the user answers. The clock is left out: little time hints at a bad move.
QUESTION = (
    "id white black white_rating black_rating time_class date_played color san uci"
    " fen_before last_move"
).split()

SO_FAR = """
select count(*) filter (where unsafe)::int as unsafe,
  count(*) filter (where unsafe and found)::int as found,
  count(*) filter (where unsafe and reply is not null and not found)::int as felt,
  count(*) filter (where not unsafe)::int as safe,
  count(*) filter (where not unsafe and reply is null)::int as trusted
from public.spot_tries where user_id = %s
"""


def _after(fen: str, uci: str) -> tuple[chess.Board, chess.Move, chess.Board]:
    board, move = chess.Board(fen), chess.Move.from_uci(uci)
    after = board.copy(stack=False)
    after.push(move)
    return board, move, after


def _taking_back(board: chess.Board, square: int) -> int:
    """The most a capture on that square wins."""
    captures = (move for move in board.generate_legal_captures() if move.to_square == square)
    return max((motifs.exchange(board, move) for move in captures), default=0)


@lru_cache(maxsize=50_000)
def is_safe(fen: str, uci: str, color: str, cp_after: int) -> bool:
    """Whether a good move is one where nothing gets lost. A move can also be good because a
    piece is lost anyway, and calling that safe would teach the wrong thing. So the eval has
    to agree with the pieces on the board. A piece that looks free can still be there, and
    then taking it doesn't work: those are the best ones to ask."""
    board, move, after = _after(fen, uci)
    lead = motifs.lead(after, board.turn)
    if taken := board.piece_at(move.to_square):  # a trade isn't over yet
        lead -= min(motifs.value(taken), _taking_back(after, move.to_square))
    return (cp_after if color == "white" else -cp_after) >= 100 * lead - 100


@lru_cache(maxsize=50_000)
def looks(fen: str, uci: str) -> tuple:
    """What can be seen without judging it: whether the opponent has a check or can take a
    piece at all, and the kind of move. Safe and unsafe moves have to be alike in this, or it
    would give the answer away."""
    board, move, after = _after(fen, uci)
    return (
        any(after.gives_check(reply) for reply in after.legal_moves),
        any(
            motifs.value(after.piece_at(reply.to_square)) >= motifs.BIG
            for reply in after.generate_legal_captures()
            if after.piece_at(reply.to_square)
        ),
        board.is_capture(move),
        board.is_check(),
        board.piece_type_at(move.from_square),
    )


def difference(one: dict, other: dict) -> float:
    pairs = zip(looks(one["fen_before"], one["uci"]), looks(other["fen_before"], other["uci"]))
    return (
        sum(a != b for a, b in pairs)
        + (one["phase"] != other["phase"])
        + abs(one["win_before"] - other["win_before"]) / 15
    )


def allowed(conn: Connection, user_id: UUID) -> list[dict]:
    """The moves left that allowed a tactic."""
    ids = [id for id, both in motifs.for_user(conn, user_id).items() if both["allowed"]]
    return conn.execute(ALLOWED, {"user_id": user_id, "ids": ids}).fetchall()


def pick(unsafe: list[dict], fine: list[dict]) -> list[dict]:
    """A shuffled round. Each safe move is the most similar one to an unsafe move in it."""
    chosen = random.sample(unsafe, random.choice(UNSAFE))
    pool = [
        found for found in fine
        if is_safe(found["fen_before"], found["uci"], found["color"], found["cp_after"])
    ]
    safe = []
    for at in range(min(SIZE - len(chosen), len(pool))):
        like = chosen[at % len(chosen)]
        best = min(pool, key=lambda found: difference(found, like))
        pool.remove(best)
        safe.append(best)
    if len(chosen) + len(safe) < SIZE:
        return []
    return random.sample(chosen + safe, SIZE)


async def judge(found: dict, reply: str) -> dict:
    """The opponent's reply, judged like a puzzle answer from their side."""
    line = found["punishing_line"] or [found["best_reply"]]
    best = {
        "move": line[0], "line": line, "cp": found["cp_after"], "mate": found["mate_after"],
        "win": 100 - found["win_after"],
    }
    theirs = {
        "color": "black" if found["color"] == "white" else "white",
        "uci": None,  # what they played in the game says nothing here
        "top_moves": [best],
        "moves_before": [*found["moves_before"], found["uci"]],
    }
    return await judge_move(live, theirs, reply)


def punishes(found: dict, judgement: dict) -> bool:
    """Whether the move is a mistake after that reply. It doesn't have to be the best one:
    seeing any real danger is what counts. Also asked for safe moves, since pass 1 can have
    missed something that the user sees."""
    mine = judgement["win"] if found["color"] == "white" else 100 - judgement["win"]
    return found["win_before"] - mine >= COSTS


@router.get("/api/spot")
def next_round():
    """A round without the answers. Only full ones: with fewer unsafe moves left than a round
    can have, their number would be known."""
    user_id = current_user_id()
    with connect() as conn:
        unsafe = allowed(conn, user_id)
        positions = []
        if len(unsafe) >= max(UNSAFE):
            positions = pick(unsafe, conn.execute(FINE, {"user_id": user_id}).fetchall())
    return {"positions": [{name: found[name] for name in QUESTION} for found in positions]}


@router.get("/api/spot/so-far")
def so_far():
    with connect() as conn:
        return conn.execute(SO_FAR, (current_user_id(),)).fetchone()


class Answer(BaseModel):
    reply: UciMove | None  # how the opponent punishes it, None = it's safe


@router.post("/api/spot/{move_id}")
async def answer(move_id: int, body: Answer):
    """Judges the answer, saves the first one and explains it."""
    user_id = current_user_id()

    def find():
        with connect() as conn:
            found = conn.execute(
                f"{FOUND} and m.id = %(id)s", {"user_id": user_id, "id": move_id}
            ).fetchone()
            tactic = motifs.tactics(*(found[name] for name in motifs.INPUTS)) if found else None
            # Bad moves without a tactic are never asked, since they have no clear answer.
            good = found and found["label"] == "good"
            if not found or not (found["best_reply"] if good else tactic["allowed"]):
                raise HTTPException(404, "That move isn't there anymore.")
            found["moves_before"] = moves_before(conn, found)
            return found, None if good else tactic["allowed"]

    found, tactic = await run_in_threadpool(find)
    judgement = await judge(found, body.reply) if body.reply else None
    hit = bool(judgement and punishes(found, judgement))
    unsafe = bool(tactic) or hit

    def keep():
        with connect() as conn:
            conn.execute(
                "insert into public.spot_tries (user_id, move_id, unsafe, reply, found)"
                " values (%s, %s, %s, %s, %s) on conflict do nothing",
                (user_id, move_id, unsafe, body.reply, hit),
            )

    await run_in_threadpool(keep)
    return {
        "unsafe": unsafe,
        "found": hit,
        "judgement": judgement,
        "tactic": tactic,
        "line": found["punishing_line"] if tactic else [],
        "cp": found["cp_after"],
        "mate": found["mate_after"],
        "win": found["win_after"] if found["color"] == "white" else 100 - found["win_after"],
        "game_id": found["game_id"],
        "ply": found["ply"],
    }
