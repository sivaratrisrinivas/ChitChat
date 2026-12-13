"""Section 4.4 rules, enforced in plain code on every parser's output (rules or LLM).

- Every item_id must exist in menu.json; anything else goes to unmatched.
- heard_as is fuzzy-matched against name + sounds_like; below threshold -> unmatched.
- Quantities are whole numbers 1..20; anything else is flagged.
- Duplicate lines (same item, same modifiers) are merged.
"""
from __future__ import annotations

from .menu import CONFIRM_THRESHOLD, MATCH_THRESHOLD, get_menu, normalize
from .parser_rules import FILLERS, number_value

_KEEP = {"masala", "set", "plain"}   # filler-looking words that are part of dish names


def dish_words(heard: str) -> str:
    """Drop quantity and filler words a model may leave in heard_as ("eradu tea" -> "tea")."""
    toks = [t for t in normalize(heard).split() if t in _KEEP or not (number_value(t) or t in FILLERS)]
    return " ".join(toks) or normalize(heard)

QTY_MIN, QTY_MAX = 1, 20


def _to_int(value) -> int | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return int(f) if f == int(f) else None


def _clean_mods(mods) -> list[str]:
    if not isinstance(mods, list):
        return []
    out = []
    for m in mods:
        m = normalize(str(m))
        if m and m not in out:
            out.append(m)
    return out


def check_ticket(raw: dict, table: int | None = None) -> dict:
    """Return a ticket in the fixed schema, with code-enforced item ids and flags."""
    menu = get_menu()
    items: list[dict] = []
    unmatched: list[dict] = []
    flags: list[str] = []

    for line in raw.get("items") or []:
        if not isinstance(line, dict):
            continue
        heard = str(line.get("heard_as") or "").strip()
        item_id = line.get("item_id")
        qty = _to_int(line.get("qty", 1))
        mods = _clean_mods(line.get("modifiers"))

        resolved = None
        heard = dish_words(heard) if heard else heard
        best, best_score = menu.best_match(heard) if heard else (None, 0.0)
        if item_id in menu.items:
            own = menu.score_against(heard, item_id) if heard else 100.0
            if best and best != item_id and best_score >= MATCH_THRESHOLD and best_score > own + 10:
                resolved = best          # heard_as clearly names a different item
            elif own >= CONFIRM_THRESHOLD:
                resolved = item_id
        elif best and best_score >= MATCH_THRESHOLD:
            resolved = best

        if resolved is None:
            unmatched.append({"heard_as": heard or str(item_id or ""), "qty": qty if qty else 1,
                              "suggestions": menu.suggest(heard or str(item_id or ""))})
            continue

        entry = {"item_id": resolved, "heard_as": heard or menu.get(resolved).name.lower(),
                 "qty": qty if qty is not None else 1, "modifiers": mods}
        if qty is None or not (QTY_MIN <= qty <= QTY_MAX):
            entry["flag"] = f"quantity must be {QTY_MIN}-{QTY_MAX}"
            flags.append(f"{menu.get(resolved).name}: quantity {line.get('qty')!r} is outside {QTY_MIN}-{QTY_MAX}")
        items.append(entry)

    for u in raw.get("unmatched") or []:
        if isinstance(u, dict) and str(u.get("heard_as") or "").strip():
            heard = str(u["heard_as"]).strip()
            if any(normalize(x["heard_as"]) == normalize(heard) for x in unmatched):
                continue    # the model listed it twice
            unmatched.append({"heard_as": heard, "qty": _to_int(u.get("qty")) or 1,
                              "suggestions": u.get("suggestions") or menu.suggest(heard)})

    # Merge same item + same modifiers. If the parser says the speaker corrected
    # this item, the later line replaces the earlier one instead of adding to it.
    corrections_text = " ".join(str(c) for c in raw.get("corrections") or []).lower()
    merged: list[dict] = []
    for entry in items:
        twin = next((m for m in merged if m["item_id"] == entry["item_id"]
                     and m["modifiers"] == entry["modifiers"] and "flag" not in m and "flag" not in entry), None)
        name = menu.get(entry["item_id"]).name.split(" (")[0].lower()
        if twin and (name in corrections_text or entry["item_id"] in corrections_text):
            twin["qty"] = entry["qty"]
        elif twin:
            twin["qty"] += entry["qty"]
            if twin["qty"] > QTY_MAX:
                # Cap it as well as flag it: a quantity of 60 would be refused by the
                # database's check constraint, and a refused order is a lost order.
                twin["qty"] = QTY_MAX
                twin["flag"] = f"quantity must be {QTY_MIN}-{QTY_MAX}"
        else:
            merged.append(entry)

    t = _to_int(raw.get("table"))
    return {
        "table": t if t and 1 <= t <= 99 else table,
        "items": merged,
        "unmatched": unmatched,
        "corrections": [str(c) for c in raw.get("corrections") or []],
        "flags": flags,
    }


class OrderError(ValueError):
    pass


def check_confirmed_order(body: dict) -> list[dict]:
    """Validate the confirmed lines. The cook's edits win; we only refuse
    things that can't be cooked or billed: unknown items or bad quantities."""
    menu = get_menu()
    lines = body.get("items")
    if not isinstance(lines, list) or not lines:
        raise OrderError("order has no items")
    out = []
    for line in lines:
        item_id = line.get("item_id")
        if item_id not in menu.items:
            raise OrderError(f"unknown menu item: {item_id!r}")
        qty = _to_int(line.get("qty"))
        if qty is None or not (QTY_MIN <= qty <= QTY_MAX):
            raise OrderError(f"{menu.get(item_id).name}: quantity must be {QTY_MIN}-{QTY_MAX}")
        out.append({"item_id": item_id, "qty": qty, "modifiers": _clean_mods(line.get("modifiers")),
                    "heard_as": str(line.get("heard_as") or "")[:120]})
    return out
