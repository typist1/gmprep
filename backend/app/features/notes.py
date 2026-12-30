"""What the user wrote about a move or a game. The reasons are in docs/features/notes.md.

A note can give away the answer to a puzzle, so nothing here may be sent with a question.
"""

from uuid import UUID

from psycopg import Connection

from ..analysis.judging import board_after
from ..errors import Invalid, NotFound

LONGEST = 500  # characters
LONGEST_LINE = 60  # moves by either side

# Ply 0 is the whole game, which has no move.
PLACE = """
select m.fen_before
from public.user_games ug
join public.games g on g.id = ug.game_id
left join public.moves m on m.game_id = g.id and m.ply = %(ply)s
where ug.user_id = %(user_id)s and ug.game_id = %(game_id)s and (m.id is not null or %(ply)s = 0)
"""

# Saving the same thing again doesn't make it the newest.
SAVE = """
insert into public.notes as n (user_id, game_id, ply, text, line)
values (%(user_id)s, %(game_id)s, %(ply)s, %(text)s, %(line)s)
on conflict (user_id, game_id, ply) do update
set text = excluded.text, line = excluded.line, updated_at = now()
where (n.text, n.line) is distinct from (excluded.text, excluded.line)
"""

ALL = """
select n.game_id, n.ply, n.text, n.line, n.updated_at, m.san, m.fen_before,
  g.white, g.black, g.result, g.date_played, ug.color
from public.notes n
join public.user_games ug on ug.user_id = n.user_id and ug.game_id = n.game_id
join public.games g on g.id = n.game_id
left join public.moves m on m.game_id = n.game_id and m.ply = n.ply
where n.user_id = %s
order by n.updated_at desc, n.game_id desc, n.ply
"""


def save(
    conn: Connection, user_id: UUID, game_id: int, ply: int, text: str, line: list[str]
) -> None:
    """Replaces the note there. An empty one is deleted."""
    values = {"user_id": user_id, "game_id": game_id, "ply": ply}
    place = conn.execute(PLACE, values).fetchone()
    if place is None:
        raise NotFound("There is no such move in your games.")
    if line and not place["fen_before"]:
        raise Invalid("That line can't be played there.")
    if line:
        try:
            board_after(line, place["fen_before"])
        except Invalid:
            raise Invalid("That line can't be played there.") from None
    if text or line:
        conn.execute(SAVE, {**values, "text": text, "line": line})
    else:
        conn.execute(
            "delete from public.notes"
            " where user_id = %(user_id)s and game_id = %(game_id)s and ply = %(ply)s",
            values,
        )


def all_notes(conn: Connection, user_id: UUID) -> list[dict]:
    return conn.execute(ALL, (user_id,)).fetchall()


def of_game(conn: Connection, user_id: UUID, game_id: int) -> list[dict]:
    return conn.execute(
        "select ply, text, line from public.notes"
        " where user_id = %s and game_id = %s order by ply",
        (user_id, game_id),
    ).fetchall()
