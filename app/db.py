"""SQLite storage: orders and order_items (schema from the brief, section 4.3)."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from .config import DB_PATH
from .menu import get_menu

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    table_no    INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'billed')),
    created_at  TEXT NOT NULL,
    transcript  TEXT NOT NULL DEFAULT '',
    language    TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT 'voice' CHECK (source IN ('voice', 'sample'))
);
CREATE TABLE IF NOT EXISTS order_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    item_id         TEXT NOT NULL,
    qty             INTEGER NOT NULL CHECK (qty BETWEEN 1 AND 20),
    modifiers_json  TEXT NOT NULL DEFAULT '[]',
    heard_as        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
"""

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys = ON")
        _conn.executescript(SCHEMA)
    return _conn


def now_iso(offset_minutes: float = 0) -> str:
    t = datetime.now(timezone.utc) - timedelta(minutes=offset_minutes)
    return t.isoformat(timespec="seconds")


def create_order(table_no: int, items: list[dict], transcript: str = "", language: str = "",
                 source: str = "voice", created_at: str | None = None) -> dict:
    with _lock:
        c = conn()
        cur = c.execute(
            "INSERT INTO orders (table_no, status, created_at, transcript, language, source) VALUES (?, 'open', ?, ?, ?, ?)",
            (table_no, created_at or now_iso(), transcript, language, source),
        )
        order_id = cur.lastrowid
        c.executemany(
            "INSERT INTO order_items (order_id, item_id, qty, modifiers_json, heard_as) VALUES (?, ?, ?, ?, ?)",
            [(order_id, i["item_id"], i["qty"], json.dumps(i.get("modifiers", []), ensure_ascii=False),
              i.get("heard_as", "")) for i in items],
        )
        c.commit()
    return get_order(order_id)


def _hydrate(row: sqlite3.Row) -> dict:
    items = [
        {"item_id": r["item_id"], "qty": r["qty"], "modifiers": json.loads(r["modifiers_json"]), "heard_as": r["heard_as"]}
        for r in conn().execute("SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (row["id"],))
    ]
    priced, total = get_menu().price_lines(items)
    return {"id": row["id"], "table": row["table_no"], "status": row["status"], "created_at": row["created_at"],
            "transcript": row["transcript"], "language": row["language"], "source": row["source"],
            "items": priced, "total": total}


def get_order(order_id: int) -> dict | None:
    row = conn().execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return _hydrate(row) if row else None


def list_orders(status: str | None = None, limit: int = 100) -> list[dict]:
    if status:
        rows = conn().execute("SELECT * FROM orders WHERE status = ? ORDER BY id DESC LIMIT ?", (status, limit))
    else:
        rows = conn().execute("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,))
    return [_hydrate(r) for r in rows.fetchall()]


def set_status(order_id: int, status: str) -> dict | None:
    with _lock:
        c = conn()
        cur = c.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        c.commit()
    return get_order(order_id) if cur.rowcount else None


def count_orders() -> int:
    return conn().execute("SELECT COUNT(*) FROM orders").fetchone()[0]
