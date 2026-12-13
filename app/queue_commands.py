"""The queue's commands and its spoken lines, in plain code.

The cook says one of a handful of things into the same mic as an order:

    "fourteen ready"   "next"   "14 done"   "cancel 14"   "repeat 14"

Plain rules decide which, never the model: a misheard command that reached an LLM could
cancel the wrong order or call the wrong customer. Numbers are accepted as digits, as
English words up to fifty, and 1-10 in Kannada, Tamil, Telugu and Hindi (the tables the
order parser already uses).
"""
from __future__ import annotations

import re
import unicodedata

from .parser_rules import NUMBERS_HI, NUMBERS_KN, NUMBERS_TA, NUMBERS_TE

# ---------------------------------------------------------------- number words

_ONES = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
         "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
         "eighteen", "nineteen"]
_TENS = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty"}
_MAX_ORDER = 50

# English 1-50, spoken or written together ("twenty one", "twentyone", "forty-seven").
ENGLISH: dict[str, int] = {}
for _n in range(1, 20):
    ENGLISH[_ONES[_n]] = _n
for _t, _word in _TENS.items():
    ENGLISH[_word] = _t
    for _u in range(1, 10):
        ENGLISH[f"{_word} {_ONES[_u]}"] = _t + _u
        ENGLISH[f"{_word}{_ONES[_u]}"] = _t + _u
ENGLISH["zero"] = 0

_EN_UNITS = {_ONES[_n]: _n for _n in range(1, 10)}
# Every English tens word, including the ones past the queue's fifty: they have to be
# recognised so "ninety nine" is refused outright rather than read as a stray "nine".
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
            "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

# Spoken words are understood to fifty, as the brief asks. Digits go further: a busy
# shop gets past fifty orders in a day, and "62" must still reach order 62.
_MAX_ORDER = 50
_MAX_DIGIT = 999

# Kannada, Tamil, Telugu and Hindi 1-10, on top of the tables the order parser uses.
_INDIAN_LIMIT = 10
_NUMBER_WORDS: dict[str, int] = {}
for _table in (NUMBERS_KN, NUMBERS_TA, NUMBERS_TE, NUMBERS_HI):
    for _word, _value in _table.items():
        if 1 <= _value <= _INDIAN_LIMIT:
            _NUMBER_WORDS.setdefault(_word, _value)

_ORDINAL_NOISE = {"number", "no", "order", "table", "the", "is", "it", "for", "of", "to", "a",
                  "anna", "saar", "sir", "please", "pls", "bhaiya"}

# Menu names written the shop's formal way, and the word the cook actually calls out.
# Deliberately a short explicit list: a rule that dropped the first word would turn
# "Set Dosa" into "dosa", and set dosa is its own dish.
SPOKEN_NAMES = {"medu vada": "vada", "mysore bonda": "bonda", "ven pongal": "pongal",
                "mysore pak": "mysore pak"}


def number_in(text: str) -> int | None:
    """The order number in a phrase, whatever language it was said in.

    Returns None when nothing is said, when the words are not numbers, and when the
    number is past the limit: calling the wrong order is worse than asking again.

    Spoken words are understood up to fifty, as the brief asks. Digits are read as
    written, because a busy shop gets past fifty orders in a day.
    """
    # Split on whitespace, without a \b: in Kannada, Tamil, Telugu and Devanagari the
    # vowel signs are separate characters, and Python's \w drops those marks.
    words = [w.strip() for w in re.split(r"\s+", _clean(text)) if w.strip()]
    for i, word in enumerate(words):
        if word.isdigit():
            value = int(word)
            return value if 1 <= value <= _MAX_DIGIT else None
        if word in _NUMBER_WORDS:
            return _NUMBER_WORDS[word]
        if word in _EN_TENS:
            # "twenty one" folds to 21; "ninety nine" is past the limit, so it is refused
            # rather than falling through to the "nine" inside it.
            following = words[i + 1] if i + 1 < len(words) else ""
            value = _EN_TENS[word] + _EN_UNITS.get(following, 0)
            return value if value <= _MAX_ORDER else None
        if word in ENGLISH and ENGLISH[word]:
            return ENGLISH[word]
    return None


_QTY_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
              8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen",
              14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen",
              19: "nineteen", 20: "twenty"}


def spoken_number(n: int) -> str:
    """How a number is written out for speech: 14 -> fourteen, 47 -> forty seven, 62 -> sixty two."""
    if n in _QTY_WORDS:
        return _QTY_WORDS[n]
    tens, units = divmod(n, 10)
    word = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty",
            6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}.get(tens)
    if word:
        return f"{word} {_QTY_WORDS[units]}" if units else word
    return str(n)


def qty_word(n: int) -> str:
    return _QTY_WORDS.get(n, str(n))


# ---------------------------------------------------------------- command words

# What the cook says to move an order along. "aaytu" (Kannada), "ayyindi" (Telugu) and
# "ho gaya" (Hindi) all mean the dish is made, so they mark ready, like "ready".
READY_WORDS = ("ready", "aaytu", "aayithu", "aytu", "ayithu", "aaytu", "ayyindi", "ayyindhi",
               "ho gaya", "hogaya", "tayyar", "tayyaar", "siddha", "ready ide", "ready aaytu",
               "ready agide")
DONE_WORDS = ("done", "finished", "handed over", "handed", "delivered", "picked up",
              "given", "dispensed")
CANCEL_WORDS = ("cancel", "kansal", "cancel maadu", "cancel cheyyi", "radd", "radhu")
REPEAT_WORDS = ("repeat", "again", "once more", "phir se", "repeat maadu", "say again")
NEXT_WORDS = ("next", "next order", "next one", "adutha order", "taruva order")

# Longest phrase first, so "handed over" is not read as "handed" plus noise.
_VERBS: list[tuple[str, str]] = sorted(
    [(p, "cancel") for p in CANCEL_WORDS] + [(p, "repeat") for p in REPEAT_WORDS] +
    [(p, "done") for p in DONE_WORDS] + [(p, "ready") for p in READY_WORDS] +
    [(p, "next") for p in NEXT_WORDS],
    key=lambda pair: -len(pair[0]))

_KINDS_NEEDING_NUMBER = {"ready", "done", "cancel", "repeat"}


def _clean(text: str) -> str:
    """Lowercase, and drop punctuation but keep letters, digits and combining marks.

    Python's \\w is ASCII-minded: it drops the Kannada, Tamil, Telugu and Devanagari
    vowel signs, which would turn "ಹತ್ತು" into "ಹತ". So the marks are spelled out here.
    """
    text = (text or "").lower().replace("-", " ")
    keep = []
    for ch in text:
        if ch.isalnum() or ch.isspace() or unicodedata.category(ch).startswith("M"):
            keep.append(ch)
        else:
            keep.append(" ")
    return re.sub(r"\s+", " ", "".join(keep)).strip()


def _in_words(phrase: str, text: str) -> bool:
    """True when the phrase appears as whole words, counted in the text's own words.

    A regex \\b will not do: it treats a combining mark as a boundary, so "ready" would
    match inside "readyಎರಡು".
    """
    words = text.split()
    target = phrase.split()
    span = len(target)
    if not span or len(words) < span:
        return False
    return any(words[i:i + span] == target for i in range(len(words) - span + 1))


def _verb(text: str) -> str | None:
    """Which command the words carry, if any."""
    for phrase, kind in _VERBS:
        if _in_words(phrase, text):
            return kind
    return None


def parse_command(text: str) -> dict:
    """Read a spoken line as a queue command.

    kind is one of next / ready / done / cancel / repeat, ask_number when the command named
    no order, or none when this is not a command at all (so it is a new order).
    """
    cleaned = _clean(text)
    kind = _verb(cleaned)
    if kind is None:
        return {"kind": "none", "number": None, "said": (text or "").strip()}

    number = number_in(cleaned)
    if kind == "next":
        return {"kind": "next", "number": None, "said": (text or "").strip()}
    if kind in _KINDS_NEEDING_NUMBER and number is None:
        # A command with nothing to act on, or a bare word. Not an order, so the app asks.
        return {"kind": "ask_number", "wanted": kind, "number": None, "said": (text or "").strip()}
    return {"kind": kind, "number": number, "said": (text or "").strip()}


# ---------------------------------------------------------------- spoken lines

def _item_phrase(order: dict) -> str:
    """ "two idli, one vada" from an order's lines, for speaking aloud.

    The notes are spoken too: "one masala dosa, less oil" - a note the cook cannot
    hear is a note the kitchen never gets.
    """
    parts = []
    for line in order.get("items") or []:
        name = (line.get("name") or line.get("item_id") or "").split(" (")[0].strip().lower()
        name = SPOKEN_NAMES.get(name, name)
        part = f"{qty_word(int(line.get('qty', 1)))} {name}"
        notes = [str(m) for m in (line.get("modifiers") or []) if str(m).strip()]
        if notes:
            part += ", " + ", ".join(notes)
        parts.append(part)
    return ", ".join(parts)


def _item_sentences(order: dict) -> str:
    """One sentence per dish, for the readback: "One masala dosa, less oil. Two idli." """
    parts = []
    for line in order.get("items") or []:
        name = (line.get("name") or line.get("item_id") or "").split(" (")[0].strip().lower()
        name = SPOKEN_NAMES.get(name, name)
        part = f"{qty_word(int(line.get('qty', 1)))} {name}"
        notes = [str(m) for m in (line.get("modifiers") or []) if str(m).strip()]
        if notes:
            part += ", " + ", ".join(notes)
        parts.append(part[0].upper() + part[1:])
    return ". ".join(p.rstrip(".") for p in parts)


def order_readback(order: dict) -> str:
    """What the cook hears back after taking an order.

    "Number fourteen: one masala dosa, less oil. Two idli, extra chutney."
    """
    body = _item_sentences(order) or "no items"
    head = f"Number {spoken_number(order['order_no'])}"
    return f"{head}: {body}."


def ready_announcement(order: dict) -> str:
    """What is said out loud when an order is ready.

    "Number fourteen: one masala dosa, less oil. Two idli, extra chutney. Ready."
    """
    body = _item_sentences(order)
    head = f"Number {spoken_number(order['order_no'])}"
    return f"{head}: {body}. Ready." if body else f"{head}. Ready."


def status_line(order: dict) -> str:
    """A one-line summary for the screen and the log."""
    return f"#{order.get('order_no')} {order.get('status', '')} · {_item_phrase(order)}"
