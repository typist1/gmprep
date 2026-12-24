"""Live Stockfish for the board. One engine that looks at one position at a time."""

import asyncio
import itertools
from collections.abc import AsyncIterator, Callable

import chess
import chess.engine

from .analysis import ENGINE_OPTIONS, line_from, score_values
from .config import stockfish_path

LINES = 2
CHECK_SECONDS = 10  # keeps a hard position from leaving the user waiting
LIMIT = chess.engine.Limit(depth=22, time=15)


class LiveEngine:
    def __init__(self) -> None:
        self._engine = None
        self._search = None
        self._one_at_a_time = asyncio.Lock()
        self._tickets = itertools.count(1)
        self._latest = 0

    async def _start(self):
        if self._engine is None:
            _, engine = await chess.engine.popen_uci(stockfish_path(), setpgrp=True)
            await engine.configure(ENGINE_OPTIONS)
            self._engine = engine
        return self._engine

    async def evaluate(
        self, board: chess.Board, limit: chess.engine.Limit = LIMIT, count: int = LINES
    ) -> AsyncIterator[dict]:
        """Yields a deeper result each time, with every value from White's side.

        A newer call stops this one, which then just ends early.
        """
        self._latest = ticket = next(self._tickets)
        if self._search:
            self._search.stop()
        if board.is_checkmate() or board.is_stalemate():
            cp, mate = (None, 0) if board.is_checkmate() else (0, None)
            yield {"depth": 0, **score_values(cp, mate, board.turn, chess.WHITE), "lines": []}
            return
        async with self._one_at_a_time:
            if ticket != self._latest:
                return
            try:
                engine = await self._start()
                with await engine.analysis(board, limit, multipv=count) as search:
                    self._search = search
                    if ticket != self._latest:
                        return
                    async for result in _by_depth(search, board, count):
                        yield result
            except chess.engine.EngineTerminatedError:
                self._engine = None  # the next call starts a new one
                raise
            finally:
                self._search = None

    async def check(
        self,
        board: chess.Board,
        depth: int,
        settled: Callable[[dict], bool] = lambda _: False,
        seconds: float = CHECK_SECONDS,
        count: int = 1,
    ) -> dict | None:
        """The final result at this depth, or None if a newer call took over.

        Ends sooner once `settled` says a result is clear enough.
        """
        limit = chess.engine.Limit(depth=depth, time=seconds)
        result, ticket = None, None
        async for result in self.evaluate(board, limit, count):
            if ticket is None:
                ticket = self._latest
            elif ticket != self._latest:
                return None
            if settled(result) and self._search:
                self._search.stop()
        return result if ticket == self._latest else None

    async def close(self) -> None:
        if self._engine:
            engine, self._engine = self._engine, None
            await engine.quit()


async def _by_depth(search, board: chess.Board, count: int) -> AsyncIterator[dict]:
    """Groups the engine's updates, so each depth is sent once with all its lines."""
    expected = min(count, board.legal_moves.count())
    depth, lines = 0, {}
    async for info in search:
        if not info.get("pv") or "score" not in info or "depth" not in info:
            continue
        if "lowerbound" in info or "upperbound" in info:
            continue
        if info["depth"] != depth:
            depth, lines = info["depth"], {}
        lines[info.get("multipv", 1)] = line_from(info, board, chess.WHITE)
        if len(lines) == expected:
            ordered = [lines[rank] for rank in sorted(lines)]
            best = {name: ordered[0][name] for name in ("cp", "mate", "win")}
            yield {"depth": depth, **best, "lines": ordered}
            lines = {}
