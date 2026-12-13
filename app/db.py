"""SQLite storage: orders and order_items.

An older database (before the queue) is migrated in place on open: the file is copied to
`<db>.bak` once, then the orders table is rebuilt with the queue's columns and the legacy
`open` status becomes `queued`. Rows are copied, never dropped.

Order numbers count the shop's day and reset at midnight IST, not the server's midnight.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from .config import DB_PATH
from .menu import get_menu

# The shop's day, not the server's: order numbers reset at midnight IST.
IST = timezone(timedelta(hours=5, minutes=30))

# What a status may be. queued -> ready -> done is the queue; open and billed are kept
# so rows written by an older version still load.
STATUSES = ("queued", "ready", "done", "open", "billed")
ACTIVE_STATUSES = ("queued", "ready")

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no    INTEGER,
    order_date  TEXT NOT NULL DEFAULT '',
    tag         TEXT NOT NULL DEFAULT '',
    table_no    INTEGER,
    status      TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'ready', 'done', 'open', 'billed')),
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

# Created only after migration: on a legacy database the column does not exist yet.
DAY_INDEX = "CREATE INDEX IF NOT EXISTS idx_orders_day ON orders(order_date, order_no)"

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def service_date() -> str:
    """The shop's calendar day (IST), the day order numbers count within."""
    return datetime.now(IST).date().isoformat()


def now_iso(offset_minutes: float = 0) -> str:
    t = datetime.now(timezone.utc) - timedelta(minutes=offset_minutes)
    return t.isoformat(timespec="seconds")


# ---------------------------------------------------------------- migration

def _is_legacy(c: sqlite3.Connection) -> bool:
    """True when an orders table from before the queue is already on disk."""
    row = c.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'orders'").fetchone()
    if not row or not row["sql"]:
        return False
    sql = row["sql"]
    return "order_no" not in sql or "'queued'" not in sql


def _backup() -> None:
    bak = DB_PATH.parent / (DB_PATH.name + ".bak")
    if not bak.exists():
        shutil.copy2(DB_PATH, bak)


def _rebuild_orders(c: sqlite3.Connection) -> None:
    """Copy the old orders table into the queue schema. Old `open` rows become `queued`,
    and each day's rows are renumbered in the order they were placed."""
    c.execute("PRAGMA foreign_keys = OFF")
    try:
        c.execute("""
            CREATE TABLE orders_new (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                order_no    INTEGER,
                order_date  TEXT NOT NULL DEFAULT '',
                tag         TEXT NOT NULL DEFAULT '',
                table_no    INTEGER,
                status      TEXT NOT NULL DEFAULT 'queued'
                            CHECK (status IN ('queued', 'ready', 'done', 'open', 'billed')),
                created_at  TEXT NOT NULL,
                transcript  TEXT NOT NULL DEFAULT '',
                language    TEXT NOT NULL DEFAULT '',
                source      TEXT NOT NULL DEFAULT 'voice' CHECK (source IN ('voice', 'sample'))
            )
        """)
        c.execute("""
            INSERT INTO orders_new (id, order_no, order_date, tag, table_no, status, created_at,
                                    transcript, language, source)
            SELECT id,
                   ROW_NUMBER() OVER (PARTITION BY substr(created_at, 1, 10) ORDER BY id),
                   substr(created_at, 1, 10),
                   '',
                   table_no,
                   CASE status WHEN 'open' THEN 'queued' ELSE status END,
                   created_at, transcript, language, source
            FROM orders
        """)
        c.execute("DROP TABLE orders")
        c.execute("ALTER TABLE orders_new RENAME TO orders")
        c.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_orders_day ON orders(order_date, order_no)")
        c.commit()
    finally:
        c.execute("PRAGMA foreign_keys = ON")


def migrate(c: sqlite3.Connection) -> None:
    if _is_legacy(c):
        _backup()
        _rebuild_orders(c)


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys = ON")
        _conn.executescript(SCHEMA)
        migrate(_conn)                      # rebuild a pre-queue table before the day index
        _conn.execute(DAY_INDEX)
        _conn.commit()
    return _conn


def _reset_connection() -> None:
    """Throw the connection away and open a new one.

    Used when the database file has gone missing or is locked: on a venue laptop the
    file can be moved or held by another program, and the shop must keep taking orders.
    """
    global _conn
    if _conn is not None:
        try:
            _conn.close()
        except Exception:
            pass
        _conn = None
    conn()


# ---------------------------------------------------------------- orders

def create_order(items: list[dict], table_no: int | None = None, tag: str = "", transcript: str = "",
                 language: str = "", source: str = "voice", created_at: str | None = None,
                 order_no: int | None = None, order_date: str | None = None) -> dict:
    """Add an order to the queue and give it the next number of the shop's day.

    The order and its items are written in one transaction: if a line is refused, the
    whole order is rolled back, so a half-written order never sits on the board.
    """
    try:
        return _create_order(items, table_no, tag, transcript, language, source,
                              created_at, order_no, order_date)
    except sqlite3.OperationalError:
        # The database file was moved, deleted or locked: open it again and try once.
        _reset_connection()
        return _create_order(items, table_no, tag, transcript, language, source,
                              created_at, order_no, order_date)


def _create_order(items, table_no, tag, transcript, language, source,
                  created_at, order_no, order_date) -> dict:
    with _lock:
        c = conn()
        day = order_date or service_date()
        no = order_no
        if no is None:
            row = c.execute("SELECT MAX(order_no) FROM orders WHERE order_date = ?", (day,)).fetchone()
            no = (row[0] or 0) + 1
        try:
            cur = c.execute(
                "INSERT INTO orders (order_no, order_date, tag, table_no, status, created_at, transcript, language, source)"
                " VALUES (?, ?, ?, ?, 'queued', ?, ?, ?, ?)",
                (no, day, tag, table_no, created_at or now_iso(), transcript, language, source),
            )
            order_id = cur.lastrowid
            c.executemany(
                "INSERT INTO order_items (order_id, item_id, qty, modifiers_json, heard_as) VALUES (?, ?, ?, ?, ?)",
                [(order_id, i["item_id"], i["qty"], json.dumps(i.get("modifiers", []), ensure_ascii=False),
                  i.get("heard_as", "")) for i in items],
            )
            c.commit()
        except Exception:
            c.rollback()
            raise
    return get_order(order_id)


def _hydrate(row: sqlite3.Row) -> dict:
    items = [
        {"item_id": r["item_id"], "qty": r["qty"], "modifiers": json.loads(r["modifiers_json"]), "heard_as": r["heard_as"]}
        for r in conn().execute("SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (row["id"],))
    ]
    priced, total = get_menu().price_lines(items)
    return {"id": row["id"], "order_no": row["order_no"], "tag": row["tag"], "table": row["table_no"],
            "status": row["status"], "created_at": row["created_at"], "transcript": row["transcript"],
            "language": row["language"], "source": row["source"], "items": priced, "total": total}


def get_order(order_id: int) -> dict | None:
    row = conn().execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return _hydrate(row) if row else None


def get_by_order_no(order_no: int, day: str | None = None) -> dict | None:
    """The order carrying that number today. A number from an earlier day is not matched."""
    row = conn().execute("SELECT * FROM orders WHERE order_no = ? AND order_date = ? ORDER BY id DESC LIMIT 1",
                         (order_no, day or service_date())).fetchone()
    return _hydrate(row) if row else None


def _order_by(status: str | None) -> str:
    """Active orders read oldest first (the cook works the queue head); finished ones newest first."""
    if status in ("done", "billed"):
        return "id DESC"
    return "(order_no IS NULL), order_no ASC, id ASC"


def list_orders(status: str | None = None, limit: int = 100) -> list[dict]:
    if status:
        rows = conn().execute(f"SELECT * FROM orders WHERE status = ? ORDER BY {_order_by(status)} LIMIT ?",
                              (status, limit))
    else:
        rows = conn().execute(f"SELECT * FROM orders ORDER BY {_order_by(None)} LIMIT ?", (limit,))
    return [_hydrate(r) for r in rows.fetchall()]


def list_active(limit: int = 200) -> list[dict]:
    """Everything still on the board: waiting in the queue, then called and waiting to be picked up."""
    rows = conn().execute(
        f"SELECT * FROM orders WHERE status IN ('queued', 'ready', 'open') ORDER BY {_order_by(None)} LIMIT ?",
        (limit,))
    return [_hydrate(r) for r in rows.fetchall()]


def set_status(order_id: int, status: str) -> dict | None:
    if status not in STATUSES:
        return None
    if status == "open":            # an older client's "reopen" means back to the queue
        status = "queued"
    try:
        return _set_status(order_id, status)
    except sqlite3.OperationalError:
        _reset_connection()
        return _set_status(order_id, status)


def _set_status(order_id: int, status: str) -> dict | None:
    with _lock:
        c = conn()
        cur = c.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        c.commit()
    return get_order(order_id) if cur.rowcount else None


def count_orders() -> int:
    return conn().execute("SELECT COUNT(*) FROM orders").fetchone()[0]
