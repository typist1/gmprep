"""The list of the user's games, and everything about one of them for its review."""

from uuid import UUID

from psycopg import Connection

from ..analysis import clarity, motifs
from ..errors import NotFound

# The worker refreshes a claim every time it saves, so an old one means it was stopped.
CLAIMED = "claimed_at > now() - interval '2 minutes'"


def analysis_progress(conn: Connection, user_id: UUID) -> dict:
    """`analyzed` games are done with pass 1, `checked` ones with pass 2 as well.

    Move counts are about pass 1. `working` is about the worker itself.
    """
    return conn.execute(
        "with mine as ("
        "  select g.id, g.status, g.ply_count from public.games g"
        "  join public.user_games ug on ug.game_id = g.id where ug.user_id = %s"
        ") select"
        " count(*) filter (where status = 'pending') as pending,"
        " count(*) filter (where status in ('first', 'second')) as analyzed,"
        " count(*) filter (where status = 'second') as checked,"
        " count(*) filter (where status = 'failed') as failed,"
        " coalesce(sum(ply_count) filter (where status <> 'failed'), 0)::int as moves_total,"
        " (coalesce(sum(ply_count) filter (where status in ('first', 'second')), 0)"
        # Only games that were started, so a long queue doesn't read all its moves.
        "  + (select count(*) from mine p"
        "     join public.moves f on f.game_id = p.id and f.ply = 1"
        "       and (f.cp_after is not null or f.mate_after is not null)"
        "     join public.moves m on m.game_id = p.id"
        "       and (m.cp_after is not null or m.mate_after is not null)"
        "     where p.status = 'pending'))::int as moves_done,"
        f" exists (select 1 from public.games where {CLAIMED}) as working"
        " from mine",
        (user_id,),
    ).fetchone()


# From the user's side, so it depends on the color they played.
OUTCOME = """case when g.result = 'draw' then 'draw'
  when g.result = ug.color then 'won' else 'lost' end"""

# Chess.com writes "Caro Kann" and "Queens Gambit", Lichess "Caro-Kann" and "Queen's Gambit",
# and "Grünfeld" is rarely typed with its dots. All of them should be found either way.
PLAIN = """translate(lower({}),
  'áàâäãåçćčéèêëíìîïñóòôöõøúùûüý-''’', 'aaaaaaccceeeeiiiinoooooouuuuy ')"""

SHOWN = """concat_ws(' ', case ug.color when 'white' then g.black else g.white end,
  coalesce(g.opening_name, g.opening_code))"""

# Every word has to be in the opponent's name or the opening, in any order. strpos takes
# % and _ as they are, unlike `like`.
MATCHES = f"""(%(time_class)s::text is null or g.time_class = %(time_class)s)
  and (%(outcome)s::text is null or {OUTCOME} = %(outcome)s)
  and (not %(on_time)s or g.ended = 'timeout')
  and (not %(unreviewed)s or ug.reviewed_at is null)
  and not exists (select 1 from unnest(string_to_array({PLAIN.format("%(search)s::text")}, ' ')) word
    where strpos({PLAIN.format(SHOWN)}, word) = 0)"""

GAMES_PAGE = f"""
select g.id, g.source, g.url, g.white, g.black, g.white_rating, g.black_rating, g.result,
  g.ended, g.date_played, g.base_time, g.increment, g.time_class, g.rated, g.opening_code,
  g.opening_name, g.ply_count, g.status, g.white_accuracy, g.black_accuracy, ug.color,
  ug.reviewed_at is not null as reviewed,
  mine.blunders, mine.mistakes, mine.inaccuracies
from public.user_games ug
join public.games g on g.id = ug.game_id
cross join lateral (
  select count(*) filter (where m.label = 'blunder') as blunders,
    count(*) filter (where m.label = 'mistake') as mistakes,
    count(*) filter (where m.label = 'inaccuracy') as inaccuracies
  from public.moves m where m.game_id = g.id and m.color = ug.color
) mine
where ug.user_id = %(user_id)s and {MATCHES}
order by ug.imported_at desc, g.date_played desc nulls last, g.id desc
limit %(limit)s offset %(offset)s
"""

GAMES_TOTALS = f"""
select count(*) as all_games,
  count(*) filter (where {MATCHES}) as total,
  coalesce(array_agg(distinct g.time_class) filter (where g.time_class is not null), '{{}}')
    as time_classes
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %(user_id)s
"""


def list_games(
    conn: Connection,
    user_id: UUID,
    limit: int,
    offset: int,
    time_class: str | None = None,
    outcome: str | None = None,
    on_time: bool = False,
    unreviewed: bool = False,
    search: str = "",
) -> dict:
    """One page of games. `total` counts the ones that match the filters, while
    `all_games` and `time_classes` cover everything the user has."""
    values = {
        "user_id": user_id,
        "limit": limit,
        "offset": offset,
        "time_class": time_class,
        "outcome": outcome,
        "on_time": on_time,
        "unreviewed": unreviewed,
        "search": search,
    }
    totals = conn.execute(GAMES_TOTALS, values).fetchone()
    return {**totals, "games": conn.execute(GAMES_PAGE, values).fetchall()}


def get_game(conn: Connection, user_id: UUID, game_id: int) -> dict:
    """One game with its moves. Better moves are only included for the user's own side.

    `analyzing` is whether the worker is on this game right now, `working` whether it's on any.
    """
    game = conn.execute(
        "select g.id, g.source, g.url, g.white, g.black, g.white_rating, g.black_rating,"
        " g.result, g.ended, g.date_played, g.base_time, g.increment, g.time_class, g.rated,"
        " g.opening_code, g.opening_name, g.status, g.error, g.white_accuracy,"
        " g.black_accuracy, ug.color, ug.reviewed_at is not null as reviewed,"
        f" coalesce(g.{CLAIMED}, false) as analyzing,"
        f" exists (select 1 from public.games where {CLAIMED}) as working"
        " from public.user_games ug join public.games g on g.id = ug.game_id"
        " where ug.user_id = %s and g.id = %s",
        (user_id, game_id),
    ).fetchone()
    if game is None:
        raise NotFound("Game not found.")
    game["moves"] = conn.execute(
        "select m.ply, m.color, m.san, m.uci, m.clock_seconds, m.time_spent, m.cp_before,"
        " m.mate_before, m.cp_after, m.mate_after, m.best_move, m.win_before, m.win_after,"
        " m.win_lost, m.label, m.phase, mi.top_moves, mi.punishing_line,"
        " m.fen_before, mi.eval_by_depth"
        " from public.moves m"
        " left join public.mistakes mi on mi.move_id = m.id and m.color = %s"
        " where m.game_id = %s order by m.ply",
        (game["color"], game_id),
    ).fetchall()
    earlier = None
    for move in game["moves"]:
        move["clarity"] = clarity.classify(*(move[name] for name in clarity.INPUTS))
        move["fen_earlier"], earlier = earlier, move["fen_before"]
        move["tactics"] = motifs.tactics(*(move[name] for name in motifs.INPUTS))
        for name in ("fen_before", "fen_earlier", "eval_by_depth"):
            del move[name]  # only needed for those
    return game


def raise_priority(conn: Connection, user_id: UUID, game_id: int) -> None:
    """Moves an unfinished game to the front of the worker's queue."""
    conn.execute(
        "update public.games g set priority = 1 + (select max(priority) from public.games"
        "   where status in ('pending', 'first'))"
        " where g.id = %s and g.status in ('pending', 'first') and exists ("
        "   select 1 from public.user_games ug where ug.game_id = g.id and ug.user_id = %s)",
        (game_id, user_id),
    )


def set_reviewed(conn: Connection, user_id: UUID, game_id: int, reviewed: bool) -> None:
    row = conn.execute(
        "update public.user_games set reviewed_at = case when %s then now() end"
        " where user_id = %s and game_id = %s returning game_id",
        (reviewed, user_id, game_id),
    ).fetchone()
    if row is None:
        raise NotFound("Game not found.")


def moves_before(conn: Connection, game_id: int, ply: int) -> list[str]:
    """The game's moves up to a position, as UCI."""
    rows = conn.execute(
        "select uci from public.moves where game_id = %s and ply < %s order by ply",
        (game_id, ply),
    )
    return [row["uci"] for row in rows]


def get_mistake(conn: Connection, user_id: UUID, game_id: int, ply: int) -> dict:
    """One of the user's own checked mistakes, with the moves that led to it."""
    mistake = conn.execute(
        "select m.uci, m.color, m.label, m.cp_after, m.mate_after, m.win_after,"
        " mi.top_moves, mi.punishing_line"
        " from public.user_games ug"
        " join public.moves m on m.game_id = ug.game_id and m.color = ug.color"
        " join public.mistakes mi on mi.move_id = m.id"
        " where ug.user_id = %s and ug.game_id = %s and m.ply = %s and m.label <> 'good'",
        (user_id, game_id, ply),
    ).fetchone()
    if mistake is None:
        raise NotFound("There is no checked mistake here.")
    return {**mistake, "moves_before": moves_before(conn, game_id, ply)}
