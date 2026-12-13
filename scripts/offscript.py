"""Ten off-script utterances, run against a live server.

These are the things a cook says that are not in any test set: a misheard dish, a
quantity said twice, an order for an order number that is gone, a note nobody
expected. Each one must come back with words to say, and the queue must survive.

    python scripts/offscript.py [base-url]

The default is http://127.0.0.1:8000. It needs a running ChitChat; no key is needed.
"""
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def post(path, payload, timeout=45):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body)
        except json.JSONDecodeError:
            return e.code, {"detail": body[:200]}
    except urllib.error.URLError as e:
        return 0, {"detail": f"cannot reach {BASE}: {e.reason}"}


def get(path, timeout=30):
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, {"detail": e.read().decode()[:200]}
    except urllib.error.URLError as e:
        return 0, {"detail": f"cannot reach {BASE}: {e.reason}"}


# (what the cook says, what must happen)
CASES = [
    ("one masala dosa less oil",
     "a note on one dish only", lambda r: r["order"]["items"][0]["modifiers"] == ["less oil"]),
    ("two idli extra chutney, one vada parcel",
     "two notes, each on its own dish",
     lambda r: [i["modifiers"] for i in r["order"]["items"]] == [["extra chutney"], ["parcel"]]),
    ("ondu idli, rendu vada",
     "Kannada numbers", lambda r: [(i["qty"], i["item_id"]) for i in r["order"]["items"]] ==
     [(1, "idli"), (2, "vada")]),
    ("ఒక idli, రెండు vada",
     "Telugu numbers", lambda r: [(i["qty"], i["item_id"]) for i in r["order"]["items"]] ==
     [(1, "idli"), (2, "vada")]),
    ("एक idli, दो vada",
     "Hindi numbers", lambda r: [(i["qty"], i["item_id"]) for i in r["order"]["items"]] ==
     [(1, "idli"), (2, "vada")]),
    ("one masala dosa and one pav bhaji",
     "the known dish is kept, the unknown one is offered",
     lambda r: r["kind"] == "order_fix"
     and [i["item_id"] for i in r["ticket"]["items"]] == ["masala_dosa"]
     and [u["heard_as"] for u in r["ticket"]["unmatched"]] == ["pav bhaji"]),
    ("one vada double cheese",
     "a note we do not know is kept, not dropped",
     lambda r: r["order"]["items"][0]["modifiers"] == ["double cheese"]),
    ("two idli, one vada, one tea",
     "three dishes in one order",
     lambda r: len(r["order"]["items"]) == 3),
]

COMMANDS = [
    ("one ready", "calls the oldest order", lambda r: r["kind"] == "ready" and r["call"]),
    ("ready", "asks which number", lambda r: r["kind"] == "ask_number" and r["say"] == "Which number?"),
]

FAILURES = [
    ("", "silence", lambda r: bool(r.get("say"))),
    ("one pav bhaji", "a dish that is not on the menu", lambda r: "not on menu" in r.get("say", "")),
    ("ninety nine ready", "a number past fifty is refused",
     lambda r: r["kind"] == "ask_number"),
    # A number that is never on the board. The queue grows as this script runs, so
    # the only safe way to ask for a missing order is to cancel one that is already
    # gone: cancel it twice and the second time must refuse.
]


def run():
    passed = failed = 0

    print(f"Off-script utterances against {BASE}\n")

    print("--- orders ---")
    for text, what, check in CASES:
        status, r = post("/api/say", {"text": text})
        # An order comes back either queued ("order") or waiting for a tap to fix
        # ("order_fix"); both are a good answer, so the check decides.
        ok = status == 200 and ("order" in r or "ticket" in r) and check(r)
        print(f"  {'PASS' if ok else 'FAIL'}  {text!r:40} {what}")
        passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
        if not ok:
            print(f"        got {status} {json.dumps(r, ensure_ascii=False)[:220]}")

    print("\n--- commands ---")
    for text, what, check in COMMANDS:
        status, r = post("/api/command", {"text": text})
        ok = status == 200 and check(r)
        print(f"  {'PASS' if ok else 'FAIL'}  {text!r:40} {what}")
        passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
        if not ok:
            print(f"        got {status} {json.dumps(r, ensure_ascii=False)[:220]}")

    print("\n--- failures: every one must have words to say ---")
    for text, what, check in FAILURES:
        status, r = post("/api/say", {"text": text})
        ok = status == 200 and check(r)
        print(f"  {'PASS' if ok else 'FAIL'}  {text!r:40} {what}")
        passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
        if not ok:
            print(f"        got {status} {json.dumps(r, ensure_ascii=False)[:220]}")

    print("\n--- cancelling an order that is gone ---")
    # Put an order up, cancel it, then cancel it again: the second time there is
    # nothing to cancel and the phone must say so.
    status, made = post("/api/say", {"text": "one vada"})
    number = (made.get("order") or {}).get("order_no")
    status, first = post("/api/command", {"text": f"cancel {number}"})
    ok1 = status == 200 and first["kind"] == "cancel"
    print(f"  {'PASS' if ok1 else 'FAIL'}  {'cancel ' + str(number):40} the first cancel works")
    status, second = post("/api/command", {"text": f"cancel {number}"})
    ok2 = status == 200 and "already done" in second.get("say", "")
    print(f"  {'PASS' if ok2 else 'FAIL'}  {'cancel ' + str(number) + ' again':40} says it is already done")
    if not ok2:
        print(f"        got {status} {json.dumps(second, ensure_ascii=False)[:220]}")
    passed, failed = (passed + 1, failed) if ok1 else (passed, failed + 1)
    passed, failed = (passed + 1, failed) if ok2 else (passed, failed + 1)

    print("\n--- the queue survived all of it ---")
    status, orders = get("/api/orders")
    ok = status == 200 and isinstance(orders, list) and len(orders) > 0
    print(f"  {'PASS' if ok else 'FAIL'}  {len(orders) if isinstance(orders, list) else '?'} orders on the board")
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)

    print(f"\n{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run())
