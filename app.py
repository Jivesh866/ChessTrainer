"""Flask app. Run with: uv run --env-file .env app.py"""
from pathlib import Path
from threading import Lock

import chess
import chess.svg
from werkzeug.exceptions import HTTPException
from flask import Flask, Response, jsonify, render_template, request

import engine
import lichess
import repertoire as rp
import review

# The explorer writes castling as king-takes-rook; python-chess uses king moves two.
CASTLING = {"e1h1": "e1g1", "e1a1": "e1c1", "e8h8": "e8g8", "e8a8": "e8c8"}


def normalise(board, uci):
    """Convert explorer castling notation, leaving all other moves alone."""
    if uci in CASTLING and board.piece_type_at(chess.parse_square(uci[:2])) == chess.KING:
        return CASTLING[uci]
    return uci


def create_app(folder=Path(__file__).parent / "repertoires"):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
    # One repertoire in memory: this is a single-user local tool.
    rep, name, dirty = rp.read_draft(folder)
    current = {"rep": rep, "name": name, "dirty": dirty}
    draft_lock = Lock()

    def keep(**changes):
        """Record a change and autosave it."""
        with draft_lock:
            current.update(changes)
            rp.write_draft(current["rep"], folder, current["name"], current["dirty"])

    def view(path):
        return jsonify(**current["rep"].state(path), name=current["name"], dirty=current["dirty"])

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON body")
        return data

    @app.errorhandler(ValueError)
    def bad_request(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(Exception)
    def unexpected(error):
        if isinstance(error, HTTPException):
            if request.path.startswith("/api/"):
                return jsonify(error=f"HTTP {error.code}: {error.name}"), error.code
            return error
        app.logger.exception("Unhandled error")
        return jsonify(error=f"Server error: {type(error).__name__}: {error}"), 500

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
        return view(body().get("path", []))

    @app.get("/api/lines")
    def lines():
        color, every = current["rep"].color, current["rep"].lines()
        progress = review.read(folder)
        due = [line for line in every if review.is_due(progress, color, line)]
        return jsonify(color=color, lines=every, due=due)

    @app.post("/api/result")
    def result():
        data = body()
        line = data.get("line")
        if line not in current["rep"].lines():
            raise ValueError("Unknown line")
        with draft_lock:
            review.record(folder, current["rep"].color, line, data.get("correct") is True)
        return jsonify(ok=True)

    @app.post("/api/new")
    def new():
        color = body().get("color")
        if color not in ("white", "black"):
            raise ValueError("Color must be white or black")
        keep(rep=rp.Repertoire(color), name="", dirty=False)
        return view([])

    @app.post("/api/move")
    def move():
        data = body()
        path, uci = data.get("path", []), data.get("uci", "")
        rep = current["rep"]
        before = str(rep.game)
        rep.add(path, uci)
        if str(rep.game) != before:
            keep(dirty=True)
        return view(path + [uci])

    @app.post("/api/delete")
    def delete():
        path = body().get("path", [])
        current["rep"].delete(path)
        keep(dirty=True)
        return view(path[:-1])

    @app.post("/api/comment")
    def comment():
        data = body()
        path = data.get("path", [])
        current["rep"].set_comment(path, str(data.get("text", "")))
        keep(dirty=True)
        return view(path)

    @app.post("/api/import")
    def import_():
        data = body()
        color = "black" if data.get("color") == "black" else "white"
        keep(rep=rp.import_pgn(str(data.get("pgn", "")), color), name="", dirty=True)
        return view([])

    @app.get("/api/export")
    def export():
        filename = f"{current['name'] or 'repertoire'}.pgn"
        return Response(
            str(current["rep"].game) + "\n",
            mimetype="application/x-chess-pgn",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/save")
    def save():
        data = body()
        name = data.get("name", "").strip()
        exists = rp.file_for(folder, name).is_file()
        if exists and name != current["name"] and not data.get("overwrite"):
            return jsonify(error=f"'{name}' already exists", exists=True), 409
        rp.save(current["rep"], folder, name)
        keep(name=name, dirty=False)
        return jsonify(saved=rp.list_saved(folder))

    @app.post("/api/load")
    def load():
        name = body().get("name", "").strip()
        keep(rep=rp.load(folder, name), name=name, dirty=False)
        return view([])

    @app.get("/api/saved")
    def saved():
        return jsonify(saved=rp.list_saved(folder))

    @app.get("/api/engine")
    def analyse():
        board = chess.Board(request.args.get("fen", chess.STARTING_FEN))
        try:
            return jsonify(engine.analyse(board))
        except engine.EngineError as exc:
            return jsonify(error=str(exc)), 503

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