"""Flask app. Run with: uv run --env-file .env app.py"""
from pathlib import Path

import chess
import chess.svg
from flask import Flask, jsonify, render_template, request

import lichess
import repertoire as rp

# The explorer writes castling as king-takes-rook; python-chess uses king moves two.
CASTLING = {"e1h1": "e1g1", "e1a1": "e1c1", "e8h8": "e8g8", "e8a8": "e8c8"}


def normalise(board, uci):
    """Convert explorer castling notation, leaving all other moves alone."""
    if uci in CASTLING and board.piece_type_at(chess.parse_square(uci[:2])) == chess.KING:
        return CASTLING[uci]
    return uci


def create_app(folder=Path(__file__).parent / "repertoires"):
    app = Flask(__name__)
    # One repertoire in memory: this is a single-user local tool.
    current = {"rep": rp.Repertoire()}

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON body")
        return data

    @app.errorhandler(ValueError)
    def bad_request(error):
        return jsonify(error=str(error)), 400

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/pieces/<any(w, b):color><any(k, q, r, b, n, p):kind>.svg")
    def piece(color, kind):
        symbol = kind.upper() if color == "w" else kind
        svg = chess.svg.piece(chess.Piece.from_symbol(symbol))
        return svg, {"Content-Type": "image/svg+xml", "Cache-Control": "max-age=86400"}

    @app.post("/api/state")
    def state():
        return jsonify(current["rep"].state(body().get("path", [])))

    @app.get("/api/lines")
    def lines():
        return jsonify(color=current["rep"].color, lines=current["rep"].lines())

    @app.post("/api/new")
    def new():
        color = body().get("color")
        if color not in ("white", "black"):
            raise ValueError("Color must be white or black")
        current["rep"] = rp.Repertoire(color)
        return jsonify(current["rep"].state([]))

    @app.post("/api/move")
    def move():
        data = body()
        path, uci = data.get("path", []), data.get("uci", "")
        rep = current["rep"]
        rep.add(path, uci)
        return jsonify(rep.state(path + [uci]))

    @app.post("/api/delete")
    def delete():
        path = body().get("path", [])
        current["rep"].delete(path)
        return jsonify(current["rep"].state(path[:-1]))

    @app.post("/api/save")
    def save():
        rp.save(current["rep"], folder, body().get("name", ""))
        return jsonify(saved=rp.list_saved(folder))

    @app.post("/api/load")
    def load():
        current["rep"] = rp.load(folder, body().get("name", ""))
        return jsonify(current["rep"].state([]))

    @app.get("/api/saved")
    def saved():
        return jsonify(saved=rp.list_saved(folder))

    @app.get("/api/explorer")
    def explorer():
        board = chess.Board(request.args.get("fen", chess.STARTING_FEN))
        try:
            result = lichess.explore(
                board.fen(),
                request.args.get("db", "lichess"),
                ratings=request.args.get("ratings", "1600,1800,2000"),
            )
        except lichess.ExplorerError as exc:
            return jsonify(error=str(exc)), 502
        for m in result["moves"]:
            m["uci"] = normalise(board, m["uci"])
        return jsonify(result)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)