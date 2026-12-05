"""Repertoire tree, stored as a PGN game with variations."""
import io
import json
import re
from pathlib import Path

import chess
import chess.pgn

NAME_RE = re.compile(r"[A-Za-z0-9_\- ]{1,60}")


class Repertoire:
    def __init__(self, color="white", game=None):
        if game is None:
            game = chess.pgn.Game()
            game.headers["Event"] = "Repertoire"
            game.headers["RepertoireColor"] = color
        self.game = game

    @property
    def color(self):
        return self.game.headers.get("RepertoireColor", "white")

    def node(self, path):
        """Follow a list of UCI moves from the start. Raises ValueError if absent."""
        node = self.game
        for uci in path:
            move = chess.Move.from_uci(uci)
            if not node.has_variation(move):
                raise ValueError(f"Move {uci} is not in the repertoire")
            node = node.variation(move)
        return node

    def add(self, path, uci):
        node = self.node(path)
        move = chess.Move.from_uci(uci)
        if move not in node.board().legal_moves:
            raise ValueError(f"Illegal move: {uci}")
        if not node.has_variation(move):
            node.add_variation(move)

    def delete(self, path):
        """Remove the last move of the path and everything after it."""
        if not path:
            raise ValueError("Cannot delete the starting position")
        self.node(path[:-1]).remove_variation(chess.Move.from_uci(path[-1]))

    def set_comment(self, path, text):
        # Braces would end a PGN comment early.
        self.node(path).comment = text.replace("{", "(").replace("}", ")").strip()

    def lines(self):
        """Every branch as a UCI path, ending on a move by the repertoire's side."""
        mine = chess.WHITE if self.color == "white" else chess.BLACK
        found = {}
        stack = [(self.game, [], 0)]  # node, path, length up to our last move
        while stack:
            node, path, keep = stack.pop()
            if not node.variations and keep:
                found[tuple(path[:keep])] = None
            turn = node.board().turn
            for child in reversed(node.variations):
                longer = path + [child.move.uci()]
                stack.append((child, longer, len(longer) if turn == mine else keep))
        # Drop lines that are only the beginning of a longer line.
        return [
            list(a) for a in found
            if not any(len(b) > len(a) and b[:len(a)] == a for b in found)
        ]

    def state(self, path):
        node = self.node(path)
        board = node.board()
        line, walker = [], self.game
        for uci in path:
            parent = walker.board()
            walker = walker.variation(chess.Move.from_uci(uci))
            line.append({"uci": uci, "san": parent.san(walker.move)})
        return {
            "color": self.color,
            "comment": node.comment,
            "path": path,
            "fen": board.fen(),
            "turn": "white" if board.turn else "black",
            "pieces": {chess.square_name(s): p.symbol() for s, p in board.piece_map().items()},
            "legal": [m.uci() for m in board.legal_moves],
            "line": line,
            "children": [
                {"uci": c.move.uci(), "san": board.san(c.move)} for c in node.variations
            ],
            "pgn": str(self.game),
        }


def file_for(folder, name):
    name = name.strip()
    if not NAME_RE.fullmatch(name):
        raise ValueError("Name may use letters, digits, spaces, - and _ (max 60)")
    return Path(folder) / f"{name}.pgn"


def save(rep, folder, name):
    path = file_for(folder, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(str(rep.game) + "\n", encoding="utf-8")
    temp.replace(path)


def load(folder, name):
    path = file_for(folder, name)
    if not path.is_file():
        raise ValueError(f"No saved repertoire called '{name}'")
    with path.open(encoding="utf-8-sig") as handle:
        game = chess.pgn.read_game(handle)
    if game is None or game.errors:
        raise ValueError("That PGN file is empty or contains invalid moves")
    return Repertoire(game=game)


def import_pgn(text, default_color):
    """Merge every game in a PGN text into one repertoire."""
    handle = io.StringIO(text.lstrip("\ufeff"))
    result = None
    while (game := chess.pgn.read_game(handle)) is not None:
        if game.errors:
            raise ValueError("The PGN contains invalid or illegal moves")
        if game.board().fen() != chess.STARTING_FEN:
            raise ValueError("Only games from the normal starting position can be imported")
        if result is None:
            color = game.headers.get("RepertoireColor", default_color)
            result = Repertoire(color if color in ("white", "black") else default_color)
        stack = [(game, result.game)]
        while stack:
            source, target = stack.pop()
            if source.comment and source.comment not in target.comment:
                target.comment = f"{target.comment} {source.comment}".strip()
            for child in source.variations:
                match = (target.variation(child.move) if target.has_variation(child.move)
                         else target.add_variation(child.move))
                stack.append((child, match))
    if result is None or not result.game.variations:
        raise ValueError("No moves found in that PGN")
    return result


def write_draft(rep, folder, name, dirty):
    """Keep a copy of the open repertoire so a restart does not lose it."""
    path = Path(folder) / "autosave.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"name": name, "dirty": dirty, "pgn": str(rep.game)}), encoding="utf-8")
    temp.replace(path)


def read_draft(folder):
    """Return (repertoire, name, dirty), or a blank one if there is no usable draft."""
    try:
        data = json.loads((Path(folder) / "autosave.json").read_text(encoding="utf-8"))
        game = chess.pgn.read_game(io.StringIO(data["pgn"]))
        if game is None or game.errors:
            raise ValueError("bad draft")
        return Repertoire(game=game), data["name"], data["dirty"]
    except (OSError, ValueError, KeyError, TypeError):
        return Repertoire(), "", False


def list_saved(folder):
    return sorted(p.stem for p in Path(folder).glob("*.pgn"))