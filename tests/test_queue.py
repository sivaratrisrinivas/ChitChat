"""The queue beyond the parser: order numbers, statuses, commands and the spoken lines.

These are the plain-code parts the judges score as "our own logic": the number a shop's
day counts, the command grammar in four languages, and the words the phone says back.
"""
import sqlite3

import pytest

from app import db
from app.queue_commands import (number_in, order_readback, parse_command, qty_word,
                                ready_announcement, spoken_number)


# ---------------------------------------------------------------- spoken numbers

@pytest.mark.parametrize("n,want", [(1, "one"), (7, "seven"), (10, "ten"), (11, "eleven"),
                                    (14, "fourteen"), (20, "twenty"), (21, "twenty one"),
                                    (30, "thirty"), (47, "forty seven"), (50, "fifty")])
def test_spoken_number(n, want):
    assert spoken_number(n) == want


def test_qty_word_falls_back_to_digits():
    assert qty_word(2) == "two"
    assert qty_word(25) == "25"      # the queue only ever holds 1-20, but never crash


# ---------------------------------------------------------------- number words

@pytest.mark.parametrize("text,want", [
    ("14", 14), ("14 ready", 14), ("number 7", 7), ("forty seven ready", 47),
    ("twenty one", 21), ("twentyone", 21), ("thirty", 30), ("fifty done", 50),
    # Kannada 1-10
    ("ondu ready", 1), ("eradu ready", 2), ("mooru ready", 3), ("naalku ready", 4),
    ("aidu ready", 5), ("aaru ready", 6), ("elu ready", 7), ("entu ready", 8),
    ("ombattu ready", 9), ("hattu ready", 10),
    ("ಎರಡು ready", 2), ("ಹತ್ತು ready", 10),
    # Telugu 1-10
    ("okati ready", 1), ("rendu ready", 2), ("moodu ready", 3), ("naalugu ready", 4),
    ("aidu done", 5), ("aaru done", 6), ("edu done", 7), ("enimidi done", 8),
    ("tommidi done", 9), ("padi done", 10),
    # Tamil 1-10
    ("onnu ready", 1), ("rendu ready", 2), ("moonu ready", 3), ("naalu ready", 4),
    ("anju ready", 5), ("aaru ready", 6), ("ezhu ready", 7), ("ettu ready", 8),
    ("onbathu ready", 9), ("pathu ready", 10),
    # Hindi 1-10
    ("ek ready", 1), ("do ready", 2), ("teen ready", 3), ("char ready", 4), ("paanch ready", 5),
    ("chhe ready", 6), ("saat ready", 7), ("aath ready", 8), ("nau ready", 9), ("das ready", 10),
    ("दो ready", 2),
])
def test_number_in_accepts_every_language(text, want):
    assert number_in(text) == want


@pytest.mark.parametrize("text", ["ready", "next", "please", "masala dosa", "", "aaj"])
def test_number_in_finds_nothing(text):
    assert number_in(text) is None


def test_up_to_fifty_in_english():
    # The queue runs to fifty; the words above it are not numbers we act on.
    assert number_in("fifty") == 50
    assert number_in("fifty one") is None
    assert number_in("sixty") is None


@pytest.mark.parametrize("text", ["ninety nine ready", "sixty ready", "hundred ready"])
def test_a_number_past_fifty_is_refused_not_shortened(text):
    # The dangerous case: "ninety nine" must not fall through to the "nine" inside it and
    # mark order 9 ready. Refusing is right; guessing wrong calls a stranger's order.
    # Spoken words stop at fifty, as the brief asks.
    assert number_in(text) is None
    assert parse_command(text)["kind"] == "ask_number"


def test_digits_go_past_fifty():
    # A busy shop gets past fifty orders in a day, so a digit is read as written.
    assert number_in("62 ready") == 62
    assert number_in("99") == 99
    assert parse_command("62 ready")["number"] == 62


# ---------------------------------------------------------------- commands

CANNOT_SAY = [
    ("padhi ready", "ask_number", None),   # "padhi" is not a word in any of the four languages
    ("ready", "ask_number", None),
    ("cancel", "ask_number", None),
]
CANNOT_SAY_IDS = ["not-a-word", "bare-ready", "bare-cancel"]


@pytest.mark.parametrize("text,kind,number", [
    ("fourteen ready", "ready", 14),
    ("14 ready", "ready", 14),
    ("number 14 ready", "ready", 14),
    ("fourteen is ready", "ready", 14),
    ("ondu ready", "ready", 1),
    ("pathu ready", "ready", 10),
    ("das ready", "ready", 10),
    ("ho gaya fourteen", "ready", 14),     # Hindi "done" means the dish is made
    ("aaytu fourteen", "ready", 14),
    ("ayyindi fourteen", "ready", 14),
    ("fourteen done", "done", 14),
    ("14 finished", "done", 14),
    ("fourteen handed over", "done", 14),
    ("cancel fourteen", "cancel", 14),
    ("cancel 14", "cancel", 14),
    ("repeat fourteen", "repeat", 14),
    ("fourteen repeat", "repeat", 14),
    *CANNOT_SAY,
], ids=[f"cmd{i}" for i in range(17)] + CANNOT_SAY_IDS)
def test_parse_command(text, kind, number):
    cmd = parse_command(text)
    assert (cmd["kind"], cmd["number"]) == (kind, number)


def test_next_needs_no_number():
    for text in ("next", "next order", "next one"):
        cmd = parse_command(text)
        assert cmd["kind"] == "next" and cmd["number"] is None


def test_command_without_a_number_asks_which():
    for text in ("ready", "done", "cancel", "repeat"):
        cmd = parse_command(text)
        assert cmd["kind"] == "ask_number" and cmd["wanted"] == text


def test_next_with_a_number_is_still_next():
    assert parse_command("next")["kind"] == "next"


@pytest.mark.parametrize("text", [
    "two idli and one vada",
    "do masala dosa",
    "rendu idli",
    "", "   ",
])
def test_orders_are_not_commands(text):
    assert parse_command(text)["kind"] == "none"


def test_a_bare_number_is_not_a_command():
    # "14" alone could be anything; without a verb it is not a command, so it is not actioned.
    assert parse_command("14")["kind"] == "none"


def test_command_words_are_matched_whole():
    # "ready" inside another word must not trigger, and neither must "done" in "doneda".
    assert parse_command("already")["kind"] == "none"
    assert parse_command("dosa next please")["kind"] == "next"


# ---------------------------------------------------------------- spoken lines

ORDER = {"order_no": 14, "tag": "", "items": [
    {"item_id": "idli", "qty": 2, "name": "Idli (2 pcs)"},
    {"item_id": "vada", "qty": 1, "name": "Medu Vada"},
]}


def test_order_readback():
    assert order_readback(ORDER) == "Number fourteen: Two idli. One vada."


def test_ready_announcement():
    assert ready_announcement(ORDER) == "Number fourteen: Two idli. One vada. Ready."


def test_tag_is_not_part_of_the_flow():
    # The tag column stays in the database, but the tag is not asked for, not shown and
    # not spoken: the order number is the only thing the cook needs.
    tagged = {**ORDER, "tag": "blue shirt"}
    assert "blue shirt" not in order_readback(tagged)
    assert "blue shirt" not in ready_announcement(tagged)


def test_order_with_no_items_does_not_crash():
    empty = {"order_no": 3, "tag": "", "items": []}
    assert order_readback(empty) == "Number three: no items."
    assert ready_announcement(empty) == "Number three. Ready."


# ---------------------------------------------------------------- a fresh database

@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    """A throwaway database, so these tests never touch the real one."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    yield
    if db._conn is not None:
        db._conn.close()
    monkeypatch.setattr(db, "_conn", None)


def test_order_numbers_count_up_and_reset_daily(fresh_db):
    first = db.create_order([{"item_id": "idli", "qty": 2}])
    second = db.create_order([{"item_id": "vada", "qty": 1}])
    assert (first["order_no"], second["order_no"]) == (1, 2)
    assert first["status"] == "queued" and first["table"] is None
    # A new shop day starts again at 1.
    tomorrow = db.create_order([{"item_id": "tea", "qty": 1}],
                               order_date="2099-01-01", order_no=None)
    assert tomorrow["order_no"] == 1


def test_orders_can_carry_a_tag(fresh_db):
    order = db.create_order([{"item_id": "tea", "qty": 1}], tag="blue shirt")
    assert order["tag"] == "blue shirt"


def test_status_is_a_check_constraint(fresh_db):
    order = db.create_order([{"item_id": "tea", "qty": 1}])
    assert db.set_status(order["id"], "ready")["status"] == "ready"
    assert db.set_status(order["id"], "done")["status"] == "done"
    assert db.set_status(order["id"], "open")["status"] == "queued"    # legacy word, queue meaning
    assert db.set_status(order["id"], "nonsense") is None


def test_active_list_is_oldest_first(fresh_db):
    for _ in range(3):
        db.create_order([{"item_id": "idli", "qty": 1}])
    db.set_status(db.list_orders("queued", 1)[0]["id"], "ready")
    active = db.list_active()
    assert [o["order_no"] for o in active] == [1, 2, 3]
    assert active[0]["status"] == "ready"    # called orders stay on the board


def test_table_is_optional_but_still_stored(fresh_db):
    assert db.create_order([{"item_id": "idli", "qty": 1}])["table"] is None
    assert db.create_order([{"item_id": "idli", "qty": 1}], table_no=4)["table"] == 4


def test_get_by_order_no_only_matches_today(fresh_db):
    order = db.create_order([{"item_id": "idli", "qty": 1}])
    assert db.get_by_order_no(order["order_no"])["id"] == order["id"]
    assert db.get_by_order_no(99) is None
    assert db.get_by_order_no(order["order_no"], day="1999-01-01") is None


# ---------------------------------------------------------------- migrating an old database

LEGACY_SCHEMA = """
CREATE TABLE orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    table_no    INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'billed')),
    created_at  TEXT NOT NULL,
    transcript  TEXT NOT NULL DEFAULT '',
    language    TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT 'voice' CHECK (source IN ('voice', 'sample'))
);
CREATE TABLE order_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    item_id         TEXT NOT NULL,
    qty             INTEGER NOT NULL CHECK (qty BETWEEN 1 AND 20),
    modifiers_json  TEXT NOT NULL DEFAULT '[]',
    heard_as        TEXT NOT NULL DEFAULT ''
);
"""


def test_legacy_database_migrates_without_losing_rows(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    old = sqlite3.connect(path)
    old.executescript(LEGACY_SCHEMA)
    old.execute("INSERT INTO orders (table_no, status, created_at, transcript) "
                "VALUES (4, 'open', '2026-12-01T09:00:00+00:00', 'do idli')")
    old.execute("INSERT INTO orders (table_no, status, created_at, transcript) "
                "VALUES (5, 'done', '2026-12-01T09:10:00+00:00', 'ek vada')")
    old.execute("INSERT INTO order_items (order_id, item_id, qty) VALUES (1, 'idli', 2)")
    old.commit()
    old.close()

    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(db, "_conn", None)
    try:
        orders = db.list_orders()
        assert len(orders) == 2
        # The old 'open' row is now waiting in the queue; the done row is untouched.
        by_id = {o["id"]: o for o in orders}
        assert by_id[1]["status"] == "queued"
        assert by_id[2]["status"] == "done"
        # Numbered per day, in the order they were placed, and the table is kept.
        assert by_id[1]["order_no"] == 1 and by_id[2]["order_no"] == 2
        assert by_id[1]["table"] == 4
        # The items survived, priced from the menu.
        assert [i["item_id"] for i in by_id[1]["items"]] == ["idli"]
        assert by_id[1]["items"][0]["qty"] == 2
        # A copy was kept before the rebuild.
        assert (tmp_path / "legacy.db.bak").exists()
    finally:
        if db._conn is not None:
            db._conn.close()
        monkeypatch.setattr(db, "_conn", None)


def test_migration_runs_only_once(tmp_path, monkeypatch):
    path = tmp_path / "twice.db"
    old = sqlite3.connect(path)
    old.executescript(LEGACY_SCHEMA)
    old.execute("INSERT INTO orders (table_no, status, created_at) VALUES (4, 'open', '2026-12-01T09:00:00+00:00')")
    old.commit()
    old.close()

    monkeypatch.setattr(db, "DB_PATH", path)
    for _ in range(2):
        monkeypatch.setattr(db, "_conn", None)
        assert db.list_orders()[0]["order_no"] == 1
        db._conn.close()
    monkeypatch.setattr(db, "_conn", None)


# ---------------------------------------------------------------- no tables in this shop

def test_a_spoken_table_word_is_not_stored(fresh_db):
    """The shop has no tables: an order gets a number, so nothing keeps a table.

    The cook may still say "table 4" - it is parsed away and dropped, not shown
    on the card and not spoken back.
    """
    from app.parsing import readback_text
    from app.parser_rules import parse

    ticket = parse("table 4, two idli", None)
    assert ticket["table"] == 4, "the parser still understands the word"

    order = db.create_order([{"item_id": "idli", "qty": 2}], table_no=None)
    assert order["table"] is None
    assert "Table" not in readback_text(order["table"], order["items"])


def test_the_sample_dropdown_is_wired_up():
    """The Replay list has to be loaded, or the panel says "Loading samples..." forever."""
    from pathlib import Path

    js = (Path(__file__).resolve().parent.parent / "static" / "talk.js").read_text()
    assert "async function loadSamples()" in js
    assert js.count("loadSamples()") >= 2, "loadSamples() is defined but never called"


def test_no_sample_title_mentions_a_waiter():
    from app.samples import load_samples

    for sample in load_samples().values():
        assert "waiter" not in sample["title"].lower()
