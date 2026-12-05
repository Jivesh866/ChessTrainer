"""Spaced repetition for drill lines (a simple Leitner box system)."""
import json
from datetime import date, timedelta
from pathlib import Path

# Days to wait after a line reaches each box.
INTERVALS = [0, 1, 3, 7, 14, 30]


def key(color, line):
    return f"{color}:{' '.join(line)}"


def read(folder):
    try:
        data = json.loads((Path(folder) / "progress.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def is_due(progress, color, line, today=None):
    entry = progress.get(key(color, line))
    return entry is None or entry["due"] <= (today or date.today()).isoformat()


def record(folder, color, line, correct, today=None):
    today = today or date.today()
    progress = read(folder)
    entry = progress.get(key(color, line), {"box": 0})
    if not correct:
        box = 0
    elif is_due(progress, color, line, today):
        box = min(entry["box"] + 1, len(INTERVALS) - 1)
    else:
        return  # practising early does not move a line up
    due = today + timedelta(days=INTERVALS[box])
    progress[key(color, line)] = {"box": box, "due": due.isoformat()}
    path = Path(folder) / "progress.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(progress), encoding="utf-8")
    temp.replace(path)