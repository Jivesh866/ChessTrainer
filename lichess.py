"""Small client for the Lichess opening explorer (needs a personal API token)."""
import os
from functools import lru_cache

import requests

BASE_URL = "https://explorer.lichess.org"


class ExplorerError(Exception):
    pass


@lru_cache(maxsize=512)
def _fetch(db, fen, speeds, ratings, token):
    params = {"fen": fen, "moves": 12, "topGames": 0}
    if db == "lichess":
        params.update(variant="standard", speeds=speeds, ratings=ratings, recentGames=0)
    try:
        response = requests.get(
            f"{BASE_URL}/{db}",
            params=params,
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise ExplorerError("Could not reach Lichess") from exc
    if response.status_code == 401:
        raise ExplorerError("Lichess rejected the token. Check LICHESS_TOKEN.")
    if response.status_code == 429:
        raise ExplorerError("Rate limited by Lichess. Wait a minute and retry.")
    if not response.ok:
        raise ExplorerError(f"Lichess returned HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise ExplorerError("Lichess sent an unreadable response") from exc


def explore(fen, db="lichess", speeds="blitz,rapid,classical", ratings="1600,1800,2000"):
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    if not token:
        raise ExplorerError("Set LICHESS_TOKEN in .env to see Lichess statistics (see README).")
    if db not in ("lichess", "masters"):
        raise ExplorerError("Unknown database")
    data = _fetch(db, fen, speeds, ratings, token)
    moves = []
    for m in data.get("moves", []):
        total = m["white"] + m["draws"] + m["black"]
        if total:
            moves.append({
                "uci": m["uci"], "san": m["san"], "games": total,
                "white": round(100 * m["white"] / total, 1),
                "draws": round(100 * m["draws"] / total, 1),
                "black": round(100 * m["black"] / total, 1),
            })
    opening = data.get("opening") or {}
    return {"opening": " ".join(filter(None, [opening.get("eco"), opening.get("name")])), "moves": moves}
