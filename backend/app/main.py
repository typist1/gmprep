"""Puts the app together. Each feature has its addresses in `app/routes/`."""

import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import ConfigError
from .errors import DATABASE_DOWN, Problem
from .routes import (
    calculate,
    clock,
    drills,
    endgames,
    evaluate,
    explorer,
    games,
    importing,
    insights,
    notes,
    openings,
    opponents,
    playout,
    progress,
    puzzles,
    repertoire,
    spotting,
    training,
)
from .shared import live

log = logging.getLogger("uvicorn.error")

ROUTERS = [
    importing.router,
    games.router,
    evaluate.router,
    puzzles.router,
    insights.router,
    progress.router,
    openings.router,
    training.router,
    repertoire.router,
    playout.router,
    drills.router,
    clock.router,
    opponents.router,
    explorer.router,
    endgames.router,
    notes.router,
    spotting.router,
    calculate.router,
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await live.close()


app = FastAPI(title="gmPrep", lifespan=lifespan)
for router in ROUTERS:
    app.include_router(router)


@app.exception_handler(Problem)
def problem(_: Request, error: Problem):
    return JSONResponse({"detail": str(error)}, status_code=error.status)


@app.exception_handler(ConfigError)
def config_error(_: Request, error: ConfigError):
    return JSONResponse({"detail": str(error)}, status_code=500)


@app.exception_handler(psycopg.Error)
def database_error(_: Request, error: psycopg.Error):
    log.error("Database error", exc_info=error)
    return JSONResponse({"detail": DATABASE_DOWN}, status_code=503)
