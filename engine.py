"""Position analysis with a locally installed Stockfish."""
import math
import os
import shutil
from pathlib import Path
from threading import Lock

import chess
import chess.engine

_lock = Lock()  # one search at a time


class EngineError(Exception):
    pass


def find_engine():
    configured = os.environ.get("STOCKFISH_PATH", "").strip()
    if configured:
        return configured if Path(configured).is_file() else None
    # Debian and Ubuntu install to /usr/games, which is not always on PATH.
    return shutil.which("stockfish") or shutil.which("stockfish", path="/usr/games")


def format_score(score):
    """Score from White's point of view, e.g. +0.35 or #-3."""
    white = score.white()
    if white.is_mate():
        return f"#{white.mate()}"
    return f"{white.score() / 100:+.2f}"


def white_share(score):
    """How much of the eval bar belongs to White, from 0 to 100."""
    white = score.white()
    if white.is_mate():
        return 100 if white > chess.engine.Cp(0) else 0
    # Centipawns to winning chances, using the curve Lichess uses.
    cp = max(-2000, min(2000, white.score()))
    return round(100 / (1 + math.exp(-0.00368208 * cp)), 1)


def analyse(board, seconds=0.5, lines=3):
    path = find_engine()
    if not path:
        raise EngineError("Stockfish not found. Install it or set STOCKFISH_PATH in .env (see README).")
    if not board.is_valid():
        raise EngineError("That position is not valid")
    if board.is_game_over():
        winner = board.outcome().winner
        share = 50 if winner is None else 100 if winner else 0
        return {"depth": 0, "lines": [], "bar": share, "label": board.result()}
    try:
        with _lock, chess.engine.SimpleEngine.popen_uci(path) as stockfish:
            infos = stockfish.analyse(board, chess.engine.Limit(time=seconds), multipv=lines)
    except Exception as exc:  # anything the engine process can throw
        raise EngineError(f"Stockfish failed to run ({type(exc).__name__}: {exc})") from exc
    result = [
        {
            "score": format_score(info["score"]),
            "bar": white_share(info["score"]),
            "uci": info["pv"][0].uci(),
            "pv": board.variation_san(info["pv"][:8]),
        }
        for info in infos
        if info.get("pv") and "score" in info
    ]
    if not result:
        raise EngineError("Stockfish returned no analysis")
    return {
        "depth": infos[0].get("depth", 0),
        "lines": result,
        "bar": result[0]["bar"],
        "label": result[0]["score"],
    }