from datetime import date, timedelta

import chess

import engine
import lichess
import review
from app import create_app, normalise


def client(tmp_path):
    return create_app(tmp_path).test_client()


def test_save_and_load_keeps_variations(tmp_path):
    c = client(tmp_path)
    c.post("/api/move", json={"path": [], "uci": "e2e4"})
    c.post("/api/move", json={"path": ["e2e4"], "uci": "c7c5"})
    c.post("/api/move", json={"path": ["e2e4"], "uci": "e7e5"})
    assert c.post("/api/save", json={"name": "main"}).status_code == 200
    c.post("/api/new", json={"color": "black"})
    state = c.post("/api/load", json={"name": "main"}).get_json()
    assert state["color"] == "white"
    state = c.post("/api/state", json={"path": ["e2e4"]}).get_json()
    assert [m["san"] for m in state["children"]] == ["c5", "e5"]


def test_delete_and_bad_input(tmp_path):
    c = client(tmp_path)
    c.post("/api/move", json={"path": [], "uci": "d2d4"})
    assert c.post("/api/delete", json={"path": ["d2d4"]}).get_json()["children"] == []
    assert c.post("/api/move", json={"path": [], "uci": "e2e5"}).status_code == 400
    assert c.post("/api/save", json={"name": "../x"}).status_code == 400
    assert c.post("/api/load", json={"name": "missing"}).status_code == 400


def test_castling_notation():
    board = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    assert normalise(board, "e1h1") == "e1g1"
    assert normalise(board, "e1a1") == "e1c1"


def test_explorer_without_and_with_token(tmp_path, monkeypatch):
    c = client(tmp_path)
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    assert c.get("/api/explorer").status_code == 502

    class Fake:
        status_code, ok = 200, True

        def json(self):
            return {"moves": [{"uci": "e2e4", "san": "e4", "white": 5, "draws": 3, "black": 2}]}

    monkeypatch.setenv("LICHESS_TOKEN", "test")
    monkeypatch.setattr(lichess.requests, "get", lambda *a, **k: Fake())
    lichess._fetch.cache_clear()
    move = c.get("/api/explorer").get_json()["moves"][0]
    assert (move["games"], move["white"]) == (10, 50.0)


def test_drill_lines_end_on_our_move(tmp_path):
    c = client(tmp_path)
    assert c.get("/api/lines").get_json()["lines"] == []

    def add(*moves):
        for i, uci in enumerate(moves):
            c.post("/api/move", json={"path": list(moves[:i]), "uci": uci})

    add("e2e4", "e7e5", "g1f3", "b8c6")  # trailing reply is trimmed
    add("e2e4", "c7c5")  # unanswered: only a prefix of the line above
    assert c.get("/api/lines").get_json()["lines"] == [["e2e4", "e7e5", "g1f3"]]

    c.post("/api/new", json={"color": "black"})
    add("e2e4")
    assert c.get("/api/lines").get_json()["lines"] == []
    add("e2e4", "c7c5")
    add("d2d4", "d7d5")
    assert c.get("/api/lines").get_json()["lines"] == [["e2e4", "c7c5"], ["d2d4", "d7d5"]]


def test_piece_images(tmp_path):
    c = client(tmp_path)
    for name in ("wk", "bb", "bp"):
        response = c.get(f"/pieces/{name}.svg")
        assert response.status_code == 200 and b"<svg" in response.data
    assert c.get("/pieces/xx.svg").status_code == 404


def test_autosave_and_overwrite_protection(tmp_path):
    c = client(tmp_path)
    c.post("/api/move", json={"path": [], "uci": "e2e4"})
    restarted = client(tmp_path)  # a fresh app, as after a restart
    state = restarted.post("/api/state", json={"path": ["e2e4"]}).get_json()
    assert state["dirty"] is True
    assert restarted.post("/api/save", json={"name": "a"}).status_code == 200
    restarted.post("/api/new", json={"color": "white"})
    assert restarted.post("/api/save", json={"name": "a"}).status_code == 409
    assert restarted.post("/api/save", json={"name": "a", "overwrite": True}).status_code == 200


def test_notes_import_export(tmp_path):
    c = client(tmp_path)
    pgn = "1. e4 {King pawn} e5 *\n\n1. e4 c5 *\n"
    assert c.post("/api/import", json={"pgn": pgn}).status_code == 200
    state = c.post("/api/state", json={"path": ["e2e4"]}).get_json()
    assert state["comment"] == "King pawn"
    assert [m["san"] for m in state["children"]] == ["e5", "c5"]
    c.post("/api/comment", json={"path": ["e2e4"], "text": "a {b} c"})
    assert b"a (b) c" in c.get("/api/export").data
    assert c.post("/api/import", json={"pgn": "1. e5 *"}).status_code == 400
    assert c.post("/api/import", json={"pgn": ""}).status_code == 400


def test_spaced_repetition(tmp_path):
    day = date(2026, 1, 1)
    line = ["e2e4"]
    review.record(tmp_path, "white", line, True, today=day)
    assert not review.is_due(review.read(tmp_path), "white", line, today=day)
    assert review.is_due(review.read(tmp_path), "white", line, today=day + timedelta(1))
    review.record(tmp_path, "white", line, True, today=day)  # early: unchanged
    assert review.read(tmp_path)["white:e2e4"]["box"] == 1
    review.record(tmp_path, "white", line, False, today=day)
    assert review.is_due(review.read(tmp_path), "white", line, today=day)


def test_engine(tmp_path, monkeypatch):
    c = client(tmp_path)
    monkeypatch.setenv("STOCKFISH_PATH", str(tmp_path / "missing"))
    assert c.get("/api/engine").status_code == 503
    monkeypatch.delenv("STOCKFISH_PATH")
    if engine.find_engine():  # skipped on machines without Stockfish
        mate = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
        line = c.get("/api/engine", query_string={"fen": mate}).get_json()["lines"][0]
        assert (line["uci"], line["score"]) == ("a1a8", "#1")


def test_api_errors_are_json(tmp_path, monkeypatch):
    c = client(tmp_path)
    assert "404" in c.get("/api/nothing").get_json()["error"]

    def broken(board):
        raise RuntimeError("boom")

    monkeypatch.setattr(engine, "analyse", broken)
    response = c.get("/api/engine")
    assert response.status_code == 500 and "boom" in response.get_json()["error"]