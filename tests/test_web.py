import json
import threading
import time

from fastapi.testclient import TestClient

from expense_dashboard.config import Settings
from expense_dashboard.web import build_app
from conftest import TODAY


def client(db):
    return TestClient(build_app(Settings(db_path=db, poll_seconds=0.05), today=lambda: TODAY, heartbeat_seconds=0.2))


def test_page_and_snapshot(db):
    db.add(450, "Food", "2026-12-20", "Swiggy")
    c = client(db)
    assert "Expenses" in c.get("/").text
    assert c.get("/static/app.js").status_code == 200
    s = c.get("/api/snapshot").json()
    assert s["total"] == 450 and s["currency"] == "₹"
    assert c.get("/api/snapshot?month=2026-11").json()["month"] == "2026-11"
    assert c.get("/api/snapshot?month=nope").status_code == 422


def test_snapshot_without_database(tmp_path):
    r = client(tmp_path / "missing.db").get("/api/snapshot")
    assert r.status_code == 503 and "FINANCE_DB" in r.json()["error"]


def test_stream_pushes_a_new_snapshot_when_data_changes(db):
    db.add(450, "Food", "2026-12-20", "Swiggy")
    c = client(db)
    events = []
    with c.stream("GET", "/api/stream") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        lines = r.iter_lines()
        for line in lines:
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
                break
        threading.Timer(0.3, lambda: db.add(350, "Travel", "2026-12-23", "Uber")).start()
        start = time.monotonic()
        saw_heartbeat = False
        for line in lines:
            saw_heartbeat |= line.startswith(":")
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
                break
            assert time.monotonic() - start < 5
    assert [e["total"] for e in events] == [450, 800]
    assert events[1]["feed"][0]["label"] == "Uber"
    assert saw_heartbeat          # quiet periods send a keep-alive comment, not a repeated snapshot
