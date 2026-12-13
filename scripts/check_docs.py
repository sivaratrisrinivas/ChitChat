"""Every phrase the docs promise must actually work.

The README, the deck and the brief all show example orders and notes. A phrase
that is quietly dropped is worse than one that fails loudly, so each one is
run through the live app and checked: the dishes come back, and the notes
come back with them.
"""
import json
import sys
import urllib.request

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"

# (the phrase as the docs write it, the dishes, the notes)
CASES = [
    ("two idli less chutney, one masala dosa extra oil", ["idli", "masala_dosa"],
     [["less chutney"], ["extra oil"]]),
    ("one masala dosa less oil, two idli extra chutney, one vada parcel",
     ["masala_dosa", "idli", "vada"], [["less oil"], ["extra chutney"], ["parcel"]]),
    ("two masala dosa, one vada", ["masala_dosa", "vada"], [[], []]),
    ("one masala dosa no onion", ["masala_dosa"], [["no onion"]]),
    ("one masala dosa extra ghee", ["masala_dosa"], [["extra ghee"]]),
    ("one idli extra sambar", ["idli"], [["extra sambar"]]),
    ("one vada crispy", ["vada"], [["crispy"]]),
    ("one vada soft", ["vada"], [["soft"]]),
    ("one idli less spicy", ["idli"], [["less spicy"]]),
    ("one tea less sugar", ["tea"], [["less sugar"]]),
    ("one idli no sugar", ["idli"], [["no sugar"]]),
]


def post(path, payload):
    req = urllib.request.Request(B + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode())


passed = failed = 0
for text, dishes, notes in CASES:
    r = post("/api/say", {"text": text})
    items = r.get("order", {}).get("items", [])
    got_dishes = [i["item_id"] for i in items]
    got_notes = [i["modifiers"] for i in items]
    ok = got_dishes == dishes and got_notes == notes
    print(f"  {'PASS' if ok else 'FAIL'}  {text!r}")
    if not ok:
        print(f"        wanted {dishes} {notes}")
        print(f"        got    {got_dishes} {got_notes}")
        print(f"        said   {r.get('say')}")
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
