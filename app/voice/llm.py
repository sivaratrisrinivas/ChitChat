"""Transcript -> line items with one LLM call, behind a small swappable interface.

The model only maps words to menu ids and quantities. Prices, totals and the
final say on every item id stay in plain code (validate.py).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Protocol

from ..menu import get_menu
from .sarvam import CHAT_MODEL, CHAT_URL, SarvamError, post

TICKET_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["table", "items", "unmatched", "corrections"],
    "properties": {
        "table": {"type": ["integer", "null"]},
        "items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["item_id", "heard_as", "qty", "modifiers"],
            "properties": {
                "item_id": {"type": "string"},
                "heard_as": {"type": "string"},
                "qty": {"type": "integer"},
                "modifiers": {"type": "array", "items": {"type": "string"}},
            }}},
        "unmatched": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["heard_as", "qty"],
            "properties": {"heard_as": {"type": "string"}, "qty": {"type": "integer"}}}},
        "corrections": {"type": "array", "items": {"type": "string"}},
    },
}


class OrderParser(Protocol):
    name: str

    async def parse(self, transcript: str, table: int | None) -> dict: ...


@lru_cache(maxsize=1)
def _menu_prompt() -> str:
    lines = []
    for it in get_menu().items.values():
        hints = ", ".join(list(dict.fromkeys(it.sounds_like))[:6])
        lines.append(f"{it.id} | {it.name} | heard as: {hints} | notes: {', '.join(it.modifiers)}")
    return "\n".join(lines)


SYSTEM = """You turn a waiter's spoken order from a South Indian restaurant into JSON line items.
The speech mixes Kannada, Tamil, Telugu, Hindi and English, in any script. Number words can be English
(one, two), Hindi (ek, do, teen, char), Kannada (ondu, eradu, mooru / ಒಂದು, ಎರಡು, ಮೂರು), Tamil
(onnu/oru, rendu, moonu / ஒன்னு, ரெண்டு, மூணு) or Telugu (okati/oka, rendu, moodu / ఒకటి, రెండు, మూడు).
Kannada, Tamil and Telugu often put the number after the dish ("dose eradu" = 2 dosa, "idli rendu" = 2 idli).
"illa" / "kaadu" mean "no" (a correction follows); "beda" / "vendaam" / "vaddu" alone remove the last dish.

Rules:
- item_id MUST be an id from the MENU below. If a dish is not on the menu, put it in "unmatched" instead.
- heard_as = the exact words the waiter used for the dish (copy them from the transcript, same script).
- qty is a whole number. Default 1 when no number is said.
- Self-corrections: the LAST thing said wins. "ek coffee, nahi, do coffee" = 2 coffee.
  "rava dosa, nahi nahi, rava masala dosa" = only rava masala dosa. "cancel"/"beda" with nothing after removes the last dish.
  For every such change, add a short note to "corrections", e.g. "changed filter coffee qty 1 -> 2 (speaker said 'nahi, do')".
- modifiers: short lowercase English notes for that dish only, e.g. "no onion", "parcel", "no chutney",
  "less spicy", "no sugar", "strong". Translate Kannada/Tamil/Telugu/Hindi notes to English ("ಈರುಳ್ಳಿ ಬೇಡ" = "no onion",
  "சர்க்கரை வேண்டாம்" = "no sugar", "చట్నీ వద్దు" = "no chutney").
- "de do", "kodi", "beku", "kudunga", "venum", "ivvandi", "kavali", "please" are not dishes or numbers.
- Hindi "do" before a dish ALWAYS means 2 ("do masala dosa" = 2 masala dosa). "ek" = 1, "teen" = 3, "char" = 4.
- Attach a note only to the dish it was said right after. Never copy a note to other dishes. No note said = [].
- Each dish appears once: either in "items" (on the menu) or in "unmatched" (not on the menu), never both.
- table: the table number if spoken, else null.
- Never invent dishes, prices or totals. Output only the JSON object.

Example
Transcript: "Table 3, do idli, ek chai, nahi, do chai, ek plain dosa parcel, ek pizza"
Output: {"table": 3, "items": [
  {"item_id": "idli", "heard_as": "idli", "qty": 2, "modifiers": []},
  {"item_id": "tea", "heard_as": "chai", "qty": 2, "modifiers": []},
  {"item_id": "plain_dosa", "heard_as": "plain dosa", "qty": 1, "modifiers": ["parcel"]}],
 "unmatched": [{"heard_as": "pizza", "qty": 1}],
 "corrections": ["changed tea qty 1 -> 2 (speaker said 'nahi, do chai')"]}

MENU (id | name | how waiters say it | allowed notes):
"""


class SarvamChatParser:
    name = f"ai ({CHAT_MODEL})"

    def __init__(self, reasoning_effort: str | None = None):
        self.reasoning_effort = reasoning_effort

    async def parse(self, transcript: str, table: int | None) -> dict:
        body = {
            "model": CHAT_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM + _menu_prompt()},
                {"role": "user", "content": f"Selected table on screen: {table or 'none'}\nTranscript: {transcript}"},
            ],
            "temperature": 0,
            "max_tokens": 1200,
            "reasoning_effort": self.reasoning_effort,
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "ticket", "strict": True, "schema": TICKET_SCHEMA}},
        }
        data = await post("chat", CHAT_URL, timeout=30, json=body)
        try:
            content = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise SarvamError("chat", 200, f"unexpected response: {str(data)[:200]}") from e
        return _loads(content)


def _loads(content: str) -> dict:
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.M).strip()
    try:
        obj = json.loads(content)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", content, flags=re.S)
        if not m:
            raise SarvamError("chat", 200, f"no JSON in reply: {content[:200]}")
        obj = json.loads(m.group(0))
    if not isinstance(obj, dict):
        raise SarvamError("chat", 200, "reply is not a JSON object")
    return obj


def default_parser() -> OrderParser:
    return SarvamChatParser()
