"""What can go wrong in a way the user should read. The message is shown to them.

Raise these anywhere. Only main.py knows about HTTP, and turns them into answers.
"""

DATABASE_DOWN = "Could not use the database. Check DATABASE_URL and password in backend/.env."


class Problem(Exception):
    status = 500


class NotFound(Problem):
    status = 404


class Conflict(Problem):
    """It would work at another moment, like when Stockfish isn't busy."""

    status = 409


class Invalid(Problem):
    """What was asked for makes no sense, like a move that isn't legal."""

    status = 422


class Unavailable(Problem):
    """Something this needs doesn't work right now, like Stockfish or Lichess."""

    status = 503
