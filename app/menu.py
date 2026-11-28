"""The menu: loading, lookups, fuzzy matching and prices.

Prices and totals are only ever computed here, from menu.json. No model output
is trusted for money.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from rapidfuzz import fuzz, process

from .config import DATA_DIR
from .translit import to_latin

# A heard phrase must score at least this (0-100) against an item's name or
# sounds_like spelling to count as that item. Below it, the line is unmatched.
MATCH_THRESHOLD = 82
# An LLM-chosen item_id is kept if heard_as is at least this close to that item.
CONFIRM_THRESHOLD = 60
# Suggestions offered for an unmatched line must score at least this.
SUGGEST_THRESHOLD = 65


def normalize(text: str) -> str:
    """Lowercase, NFC, collapse punctuation and whitespace. Keeps Devanagari, Tamil, Telugu and Kannada."""
    text = unicodedata.normalize("NFC", text or "").lower()
    text = re.sub(r"[^\w\sऀ-ॿ஀-௿ఀ-౿ಀ-೿]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def match_key(text: str) -> str:
    """One Latin spelling for matching, whatever script the words came in."""
    return to_latin(normalize(text))


# Opening sounds that languages and spellings swap: Tamil writes t/d and k/g with one letter,
# "coffee"/"kaapi", "wada"/"vada".
_ONSET = str.maketrans({"d": "t", "g": "k", "c": "k", "b": "p", "w": "v", "z": "j"})


def _sound(word: str) -> str:
    """A word with its opening sound folded: "thosai" and "dosai" both open with "t"."""
    if len(word) > 2 and word[1] == "h" and word[0] in "tdkgpbcj":
        word = word[0] + word[2:]
    return word[0].translate(_ONSET) + word[1:]


def _same_words(heard: str, alias: str) -> bool:
    """Every heard word must plausibly be a word of the alias: a spelling of it (dose ~ dosa,
    idly ~ idli, thosai ~ dosai) opens with the same sound and is mostly the same letters, or
    is near-identical. "paneer" is neither "neer" nor "paper", so those matches are refused."""
    words = [_sound(a) for a in alias.split()]
    for w in heard.split():
        if len(w) < 3:
            continue
        w = _sound(w)
        best = max(words, key=lambda a: fuzz.ratio(w, a, processor=None))
        r = fuzz.ratio(w, best, processor=None)
        if r < 90 and (w[0] != best[0] or r < 75):
            return False
    return True


@dataclass(frozen=True)
class MenuItem:
    id: str
    name: str
    price: int
    category: str
    sounds_like: tuple[str, ...]
    modifiers: tuple[str, ...]

    def public(self) -> dict:
        return {
            "id": self.id, "name": self.name, "price": self.price, "category": self.category,
            "sounds_like": list(self.sounds_like), "modifiers": list(self.modifiers),
        }


class Menu:
    def __init__(self, raw: dict):
        self.meta = {k: v for k, v in raw.items() if k != "items"}
        self.items: dict[str, MenuItem] = {}
        for it in raw["items"]:
            item = MenuItem(
                id=it["id"], name=it["name"], price=int(it["price"]), category=it["category"],
                sounds_like=tuple(it.get("sounds_like", [])), modifiers=tuple(it.get("modifiers", [])),
            )
            self.items[item.id] = item
        # alias text -> item id, for fuzzy matching
        self._alias_text: list[str] = []
        self._alias_item: list[str] = []
        for item in self.items.values():
            for alias in {match_key(item.name), match_key(re.sub(r"\(.*?\)", "", item.name)),
                          *(match_key(s) for s in item.sounds_like)}:
                if alias:
                    self._alias_text.append(alias)
                    self._alias_item.append(item.id)

    def get(self, item_id: str) -> MenuItem | None:
        return self.items.get(item_id)

    def best_match(self, phrase: str) -> tuple[str | None, float]:
        """Closest item for a heard phrase, by whole-string similarity, skipping aliases that
        only look close because a different word contains a menu word ("paneer" ~ "neer")."""
        q = match_key(phrase)
        if not q:
            return None, 0.0
        for alias, score, idx in process.extract(q, self._alias_text, scorer=fuzz.ratio, processor=None, limit=8):
            if score >= 100 or _same_words(q, alias):
                return self._alias_item[idx], float(score)
        return None, 0.0

    def score_against(self, phrase: str, item_id: str) -> float:
        """How well a heard phrase fits one specific item (lenient)."""
        q = match_key(phrase)
        item = self.get(item_id)
        if not q or not item:
            return 0.0
        aliases = [a for a, i in zip(self._alias_text, self._alias_item) if i == item_id]
        return max(fuzz.ratio(q, a, processor=None) for a in aliases)

    def suggest(self, phrase: str, limit: int = 3) -> list[str]:
        """Ranked item ids a waiter might have meant, for the tap-to-fix picker."""
        q = match_key(phrase)
        if not q:
            return []
        # Plain ratio, not WRatio: WRatio's partial matching suggests "Tea" for "pav bhaji".
        hits = process.extract(q, self._alias_text, scorer=fuzz.ratio, processor=None, limit=limit * 6)
        out: list[str] = []
        for _, score, idx in hits:
            item_id = self._alias_item[idx]
            if score >= SUGGEST_THRESHOLD and item_id not in out:
                out.append(item_id)
            if len(out) == limit:
                break
        return out

    def price_lines(self, items: list[dict]) -> tuple[list[dict], int]:
        """Attach name, unit price and line total to each line. Returns (lines, total)."""
        priced, total = [], 0
        for line in items:
            item = self.get(line["item_id"])
            if not item:
                continue
            line_total = item.price * int(line["qty"])
            total += line_total
            priced.append({**line, "name": item.name, "price": item.price, "line_total": line_total})
        return priced, total

    def public(self) -> dict:
        return {**self.meta, "items": [i.public() for i in self.items.values()]}


@lru_cache(maxsize=1)
def get_menu() -> Menu:
    with open(DATA_DIR / "menu.json", encoding="utf-8") as f:
        return Menu(json.load(f))
