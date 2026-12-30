from app import kept
from app.analysis import clarity, jobs, motifs
from app.features import insights

from .conftest import USER_A, USER_B
from .test_insights import TODAY, add_games, client, load, section  # noqa: F401


def touch(conn, game: int) -> None:
    """What the worker does with every group of moves it saves."""
    conn.execute("update public.games set claimed_at = now() where id = %s", (game,))


def reading(conn) -> tuple[kept.ByGame, list]:
    """Each user's own mistakes, and which rows had to be read."""
    read = []
    query = """select mi.id, mi.game_id from public.user_games ug
      join public.mistakes mi on mi.game_id = ug.game_id
      where ug.user_id = %(user_id)s and ug.game_id = any(%(games)s)"""

    def make(row):
        read.append(row["game_id"])
        return row["game_id"]

    return kept.ByGame(query, make), read


def test_only_changed_games_are_read_again(conn):
    add_games(conn, 3, lambda game, move: move == 5)
    games = sorted(kept.versions(conn, USER_A))
    mine, read = reading(conn)
    first = mine.load(conn, USER_A)
    assert sorted(read) == games and sorted(first.values()) == games
    read.clear()
    assert mine.load(conn, USER_A) == first and not read
    touch(conn, games[1])
    assert mine.load(conn, USER_A) == first and read == [games[1]]
    read.clear()
    conn.execute("delete from public.games where id = %s", (games[0],))
    assert sorted(mine.load(conn, USER_A).values()) == games[1:] and not read


def test_users_never_share(conn):
    add_games(conn, 1, lambda game, move: move == 5)
    mine, _ = reading(conn)
    assert len(mine.load(conn, USER_A)) == 1
    assert mine.load(conn, USER_B) == {}
    newest = kept.Newest()
    assert newest.get(conn, USER_A, (), lambda: "a") == "a"
    assert newest.get(conn, USER_B, (), lambda: "b") == "b"


def test_newest_results(conn):
    add_games(conn, 1)
    newest, worked = kept.Newest(most=2), []

    def get(about):
        return newest.get(conn, USER_A, (about,), lambda: worked.append(about) or len(worked))

    assert [get("x"), get("x"), get("y"), get("x")] == [1, 1, 2, 1]
    get("z")  # there's only room for two, and y was used longest ago
    assert get("x") == 1 and get("y") == 4
    touch(conn, next(iter(kept.versions(conn, USER_A))))
    assert get("y") == 5


def test_everything_the_worker_saves_changes_the_version(conn):
    add_games(conn, 1)
    conn.execute("update public.games set status = 'pending', claimed_at = null")
    game = jobs.claim_next(conn)
    seen = [kept.versions(conn, USER_A)]

    def changed() -> bool:
        seen.append(kept.versions(conn, USER_A))
        return seen[-1] != seen[-2]

    claim = jobs.save_evals(conn, game["id"], game["claimed_at"], [])
    assert changed()
    move = conn.execute("select id from public.moves order by ply limit 1").fetchone()
    values = {"label": "blunder"}
    mistake = {"punishing_line": [], "top_moves": [], "eval_by_depth": {}, "is_puzzle": True}
    claim = jobs.save_examined(
        conn, game["id"], claim, {**move, "has_mistake": False}, values, mistake)
    assert changed()
    jobs.finish_second_pass(conn, game["id"], claim, ["white"], "Stockfish", 18)
    assert changed()


def test_insights_keep_up(conn, client):  # noqa: F811
    """Puzzle counts are always new, and the rest is as soon as a game changes."""
    add_games(conn, 2, lambda game, move: move == 5)

    def shown():
        found = load(client)
        return found["games"]["checked"], section(found, "clarity")["headline"][:14], {
            item["practice"]: item["ready"]
            for part in found["sections"] for item in part["practice"]}

    checked, headline, ready = shown()
    assert (checked, headline) == (2, "Your 2 puzzles") and 2 in ready.values()
    conn.execute(
        "insert into public.puzzle_progress (user_id, mistake_id, next_due)"
        " select %s, id, %s::date + 3 from public.mistakes", (USER_A, TODAY))
    assert shown() == (checked, headline, dict.fromkeys(ready, 0))
    game = next(iter(kept.versions(conn, USER_A)))
    conn.execute("update public.games set status = 'first' where id = %s", (game,))
    assert shown()[0] == 1


def test_the_real_ones(conn):
    add_games(conn, 1, lambda game, move: move == 5)
    ids = {row["id"] for row in conn.execute("select id from public.mistakes")}
    for module in (clarity, motifs):
        assert set(module.for_user(conn, USER_A)) == ids
        assert module.for_user(conn, USER_B) == {}
    assert insights.build(conn, USER_B, TODAY)["sections"] == []
