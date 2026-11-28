"""Rough Kannada / Devanagari -> Latin transliteration, for matching only.

Speech-to-text returns dish names in whatever script it likes, often mixed
("1 set ದೋಸೆ"). Matching everything in one Latin form lets "ದೋಸೆ", "dose" and
"dosa" meet. It's deliberately simple: no schwa deletion rules, no accents.
"""
from __future__ import annotations

# Shared consonant/vowel sounds, keyed by offset from each script's block start.
# Kannada block starts at U+0C80, Devanagari at U+0900; the layouts line up.
_CONS = {
    0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "n",
    0x1A: "ch", 0x1B: "chh", 0x1C: "j", 0x1D: "jh", 0x1E: "n",
    0x1F: "t", 0x20: "th", 0x21: "d", 0x22: "dh", 0x23: "n",
    0x24: "t", 0x25: "th", 0x26: "d", 0x27: "dh", 0x28: "n",
    0x2A: "p", 0x2B: "ph", 0x2C: "b", 0x2D: "bh", 0x2E: "m",
    0x2F: "y", 0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x35: "v",
    0x36: "sh", 0x37: "sh", 0x38: "s", 0x39: "h", 0x5E: "f",
}
_VOWELS = {0x05: "a", 0x06: "aa", 0x07: "i", 0x08: "ii", 0x09: "u", 0x0A: "uu", 0x0B: "ru",
           0x0E: "e", 0x0F: "e", 0x10: "ai", 0x12: "o", 0x13: "o", 0x14: "au"}
_SIGNS = {0x3E: "aa", 0x3F: "i", 0x40: "ii", 0x41: "u", 0x42: "uu", 0x43: "ru",
          0x46: "e", 0x47: "e", 0x48: "ai", 0x4A: "o", 0x4B: "o", 0x4C: "au"}
_VIRAMA = 0x4D
_ANUSVARA = 0x02
_NUKTA = 0x3C
# Devanagari-only: its short e/o signs sit at different offsets.
_DEVA_SIGNS = {0x47: "e", 0x48: "ai", 0x4B: "o", 0x4C: "au"}
_DEVA_VOWELS = {0x0F: "e", 0x10: "ai", 0x13: "o", 0x14: "au"}


def _block(ch: str) -> tuple[int, str] | None:
    cp = ord(ch)
    if 0x0C80 <= cp <= 0x0CFF:
        return cp - 0x0C80, "kn"
    if 0x0900 <= cp <= 0x097F:
        return cp - 0x0900, "hi"
    return None


def to_latin(text: str) -> str:
    out: list[str] = []
    pending_a = False            # a consonant waiting for its inherent "a"
    for ch in text:
        b = _block(ch)
        if b is None:
            if pending_a:
                out.append("a")
                pending_a = False
            out.append(ch)
            continue
        off, script = b
        if off in _CONS:
            if pending_a:
                out.append("a")
            out.append(_CONS[off])
            pending_a = True
        elif off == _VIRAMA:
            pending_a = False
        elif off in _SIGNS or (script == "hi" and off in _DEVA_SIGNS):
            sign = _DEVA_SIGNS.get(off) if script == "hi" else None
            out.append(sign or _SIGNS[off])
            pending_a = False
        elif off in _VOWELS or (script == "hi" and off in _DEVA_VOWELS):
            if pending_a:
                out.append("a")
                pending_a = False
            out.append((_DEVA_VOWELS.get(off) if script == "hi" else None) or _VOWELS[off])
        elif off == _ANUSVARA:
            if pending_a:
                out.append("a")
                pending_a = False
            out.append("n")
        elif off == _NUKTA:
            continue
        elif 0x66 <= off <= 0x6F:     # digits
            if pending_a:
                out.append("a")
                pending_a = False
            out.append(str(off - 0x66))
        else:
            continue
    if pending_a:
        out.append("a")
    return "".join(out)
