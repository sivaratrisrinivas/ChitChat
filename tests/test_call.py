"""The phone calls the customer: the spoken line travels with the order.

Both ways an order gets called - a voice command and a tap on the board - must send
the same words, so a phone propped by the tawa says exactly what the server would.
"""
import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.queue_commands import ready_announcement


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A throwaway database, so these tests never touch the real one."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "call.db")
    monkeypatch.setattr(db, "_conn", None)
    with TestClient(app) as c:
        yield c
    if db._conn is not None:
        db._conn.close()
    monkeypatch.setattr(db, "_conn", None)


def test_the_ready_command_speaks_the_order(client):
    r = client.post("/api/command", json={"text": "one ready"})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "ready"
    assert body["say"].endswith("Ready.")
    assert body["call"] is True


def test_the_next_command_speaks_the_order(client):
    r = client.post("/api/command", json={"text": "next"})
    body = r.json()
    assert body["kind"] == "next"
    assert body["say"].endswith("Ready.")
    assert body["call"] is True


def test_tapping_ready_sends_the_spoken_line(client):
    order = client.post("/api/orders", json={"items": [{"item_id": "idli", "qty": 2}]}).json()
    r = client.patch(f"/api/orders/{order['id']}", json={"status": "ready"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    # The PATCH reply carries the words the board will speak.
    assert body["say"] == ready_announcement(body)


def test_the_spoken_line_includes_the_notes(client):
    order = client.post("/api/orders", json={
        "items": [{"item_id": "masala_dosa", "qty": 1, "modifiers": ["less oil"]},
                  {"item_id": "idli", "qty": 2, "modifiers": ["extra chutney"]}]}).json()
    r = client.patch(f"/api/orders/{order['id']}", json={"status": "ready"})
    say = r.json()["say"]
    assert "less oil" in say
    assert "extra chutney" in say
    assert say.endswith("Ready.")


def test_a_done_order_has_nothing_to_say(client):
    order = client.post("/api/orders", json={"items": [{"item_id": "idli", "qty": 2}]}).json()
    r = client.patch(f"/api/orders/{order['id']}", json={"status": "done"})
    assert r.json()["say"] == ""


def test_the_queue_still_answers_after_a_call(client):
    # The call must not break the queue: the order is still there and still numbered.
    order = client.post("/api/orders", json={"items": [{"item_id": "idli", "qty": 2}]}).json()
    client.patch(f"/api/orders/{order['id']}", json={"status": "ready"})
    listed = client.get("/api/orders", params={"status": "ready"}).json()
    assert order["order_no"] in [o["order_no"] for o in listed]
