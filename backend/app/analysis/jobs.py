"""How the worker takes games and saves results. A game's `claimed_at` value is
its ticket: if it changed, another worker has taken over."""

from datetime import datetime

from psycopg import Connection
from psycopg.types.json import Jsonb

# A game gets both passes before the next one starts, so a long queue of old games never
# keeps a new one from its puzzles. Opened games go first, then the newest.
CLAIM_NEXT = """
update public.games set claimed_at = clock_timestamp()
where id = (
  select id from public.games
  where status in ('pending', 'first')
    and (claimed_at is null or claimed_at < now() - interval '10 minutes')
  order by priority desc, date_played desc nulls last, id desc
  limit 1
  for update skip locked
)
returning id, white, black, status, second_depth, claimed_at
"""

SAVE_EVALS = """
update public.moves m set
  cp_before = v.cp_before, mate_before = v.mate_before,
  cp_after = v.cp_after, mate_after = v.mate_after, best_move = v.best_move,
  win_before = v.win_before, win_after = v.win_after, win_lost = v.win_lost,
  label = v.label, phase = v.phase
from jsonb_to_recordset(%s) as v(
  id bigint, cp_before int, mate_before int, cp_after int, mate_after int, best_move text,
  win_before real, win_after real, win_lost real, label text, phase text)
where m.id = v.id and m.game_id = %s
"""


# The user's own moves that pass 1 found bad, plus any that already have a row.
MOVES_TO_EXAMINE = """
select m.id, m.ply, mi.id is not null as has_mistake
from public.moves m left join public.mistakes mi on mi.move_id = m.id
where m.game_id = %s and m.color = any(%s) and (m.win_lost >= 5 or mi.id is not null)
order by m.ply
"""

SAVE_MISTAKE = """
insert into public.mistakes
  (game_id, move_id, punishing_line, top_moves, eval_by_depth, is_puzzle)
values (%(game_id)s, %(move_id)s, %(punishing_line)s, %(top_moves)s, %(eval_by_depth)s,
  %(is_puzzle)s)
on conflict (move_id) do update set
  punishing_line = excluded.punishing_line, top_moves = excluded.top_moves,
  eval_by_depth = excluded.eval_by_depth, is_puzzle = excluded.is_puzzle
"""


class ClaimLost(Exception):
    pass


def claim_next(conn: Connection) -> dict | None:
    return conn.execute(CLAIM_NEXT).fetchone()


def load_moves(conn: Connection, game_id: int) -> list[dict]:
    return conn.execute(
        "select id, uci, cp_before, mate_before, cp_after, mate_after"
        " from public.moves where game_id = %s order by ply",
        (game_id,),
    ).fetchall()


def _refresh(conn: Connection, game_id: int, claim: datetime) -> datetime:
    refreshed = conn.execute(
        "update public.games set claimed_at = clock_timestamp()"
        " where id = %s and claimed_at = %s returning claimed_at",
        (game_id, claim),
    ).fetchone()
    if refreshed is None:
        raise ClaimLost
    return refreshed["claimed_at"]


def save_evals(conn: Connection, game_id: int, claim: datetime, rows: list[dict]) -> datetime:
    """Saves a group of moves and refreshes the claim. Returns the new claim."""
    with conn.transaction():
        claim = _refresh(conn, game_id, claim)
        conn.execute(SAVE_EVALS, (Jsonb(rows), game_id))
    return claim


def player_colors(conn: Connection, game_id: int) -> list[str]:
    """The sides our users played."""
    rows = conn.execute(
        "select distinct color from public.user_games where game_id = %s order by color",
        (game_id,),
    )
    return [row["color"] for row in rows]


def moves_to_examine(conn: Connection, game_id: int, colors: list[str]) -> list[dict]:
    return conn.execute(MOVES_TO_EXAMINE, (game_id, colors)).fetchall()


def save_examined(
    conn: Connection, game_id: int, claim: datetime, move: dict, values: dict, mistake: dict
) -> datetime:
    """Saves one move from pass 2 and refreshes the claim. Returns the new claim."""
    with conn.transaction():
        claim = _refresh(conn, game_id, claim)
        columns = ", ".join(f"{name} = %({name})s" for name in values)
        conn.execute(
            f"update public.moves set {columns} where id = %(id)s and game_id = %(game_id)s",
            {**values, "id": move["id"], "game_id": game_id},
        )
        # An existing row is updated even if the move is fine now. Deleting it would
        # delete the user's puzzle history too.
        if values["label"] != "good" or move["has_mistake"]:
            conn.execute(
                SAVE_MISTAKE,
                {
                    "game_id": game_id,
                    "move_id": move["id"],
                    "punishing_line": Jsonb(mistake["punishing_line"]),
                    "top_moves": Jsonb(mistake["top_moves"]),
                    "eval_by_depth": Jsonb(mistake["eval_by_depth"]),
                    "is_puzzle": mistake["is_puzzle"],
                },
            )
    return claim


def finish_second_pass(
    conn: Connection,
    game_id: int,
    claim: datetime,
    colors: list[str],
    engine_name: str,
    depth: int,
) -> None:
    with conn.transaction():
        # Joining a game locks its row too, so nobody can join between these two steps.
        conn.execute("select 1 from public.games where id = %s for update", (game_id,))
        # If someone joined on the other side meanwhile, their moves still need pass 2.
        status = "second" if player_colors(conn, game_id) == colors else "first"
        conn.execute(
            "update public.games set status = %s, claimed_at = null, error = null,"
            " stockfish_version = %s, second_depth = %s where id = %s and claimed_at = %s",
            (status, engine_name, depth, game_id, claim),
        )


def finish_first_pass(
    conn: Connection,
    game_id: int,
    claim: datetime,
    accuracy: tuple[float | None, float | None],
    engine_name: str,
    depth: int,
) -> None:
    conn.execute(
        "update public.games set status = 'first', claimed_at = null, error = null,"
        " white_accuracy = %s, black_accuracy = %s, stockfish_version = %s, first_depth = %s"
        " where id = %s and claimed_at = %s",
        (*accuracy, engine_name, depth, game_id, claim),
    )


def mark_failed(conn: Connection, game_id: int, claim: datetime, message: str) -> None:
    conn.execute(
        "update public.games set status = 'failed', claimed_at = null, error = %s"
        " where id = %s and claimed_at = %s",
        (message[:500], game_id, claim),
    )


def release(conn: Connection, game_id: int, claim: datetime) -> None:
    conn.execute(
        "update public.games set claimed_at = null where id = %s and claimed_at = %s",
        (game_id, claim),
    )
