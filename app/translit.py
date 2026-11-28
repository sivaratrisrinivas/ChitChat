"""Rough Kannada / Telugu / Tamil / Devanagari -> Latin transliteration, for matching only.

Speech-to-text returns dish names in whatever script it likes, often mixed
("1 set ದೋಸೆ"). Matching everything in one Latin form lets "ದೋಸೆ", "dose" and
"dosa" meet. It's deliberately simple: no schwa deletion rules, no accents.
"""
from __future__ import annotations

# Shared consonant/vowel sounds, keyed by offset from each script's block start.
# Kannada (U+0C80), Telugu (U+0C00), Tamil (U+0B80) and Devanagari (U+0900)
# share one layout, so one table serves all four.
_CONS = {
    0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "n",
    0x1A: "ch", 0x1B: "chh", 0x1C: "j", 0x1D: "jh", 0x1E: "n",
    0x1F: "t", 0x20: "th", 0x21: "d", 0x22: "dh", 0x23: "n",
    0x24: "t", 0x25: "th", 0x26: "d", 0x27: "dh", 0x28: "n",
    0x2A: "p", 0x2B: "ph", 0x2C: "b", 0x2D: "bh", 0x2E: "m",
    0x2F: "y", 0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x35: "v",
    0x36: "sh", 0x37: "sh", 0x38: "s", 0x39: "h", 0x5E: "f",
    0x29: "n", 0x34: "l",        # Tamil ன, ழ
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


# Tamil writes k/g, t/d, p/b and ch/s with one letter each. Between vowels or
# after a nasal they're voiced ("இட்லி" = idli, "வடை" = vadai), and ச between
# vowels is "s" ("மசாலா" = masala). Doubled letters stay voiceless.
_TA_VOICED = {"k": "g", "t": "d", "p": "b", "ch": "s"}
_TA_STOPS = {0x15, 0x1A, 0x1F, 0x24, 0x2A}
_TA_NASALS = {0x19, 0x1E, 0x23, 0x28, 0x29, 0x2E}

_BLOCKS = ((0x0C80, "kn"), (0x0C00, "te"), (0x0B80, "ta"), (0x0900, "hi"))


def _block(ch: str) -> tuple[int, str] | None:
    cp = ord(ch)
    for start, script in _BLOCKS:
        if start <= cp < start + 0x80:
            return cp - start, script
    return None


def to_latin(text: str) -> str:
    out: list[str] = []
    pending_a = False            # a consonant waiting for its inherent "a"
    prev = None                  # (offset, had virama, out index) of the last consonant
    after_vowel = False          # last sound was a vowel (Tamil voicing)
    for ch in text:
        b = _block(ch)
        if b is None:
            if pending_a:
                out.append("a")
                pending_a = False
            out.append(ch)
            prev, after_vowel = None, False
            continue
        off, script = b
        if off in _CONS:
            if pending_a:
                out.append("a")
                after_vowel = True
            sound = _CONS[off]
            if script == "ta" and off in _TA_STOPS:
                doubled = prev is not None and prev[:2] == (off, True)
                if doubled:              # un-voice the first of the pair too
                    out[prev[2]] = _CONS[off]
                after_nasal = prev is not None and prev[1] and prev[0] in _TA_NASALS
                if not doubled and (after_vowel or after_nasal):
                    sound = "j" if off == 0x1A and after_nasal else _TA_VOICED[sound]
                elif off == 0x1A and not doubled:
                    sound = "s"          # word-initial ச: "சாம்பார்" = sambar
            out.append(sound)
            pending_a = True
            prev, after_vowel = (off, False, len(out) - 1), False
        elif off == _VIRAMA:
            pending_a = False
            if prev is not None:
                prev = (prev[0], True, prev[2])
        elif off in _SIGNS or (script == "hi" and off in _DEVA_SIGNS):
            sign = _DEVA_SIGNS.get(off) if script == "hi" else None
            out.append(sign or _SIGNS[off])
            pending_a = False
            prev, after_vowel = None, True
        elif off in _VOWELS or (script == "hi" and off in _DEVA_VOWELS):
            if pending_a:
                out.append("a")
                pending_a = False
            out.append((_DEVA_VOWELS.get(off) if script == "hi" else None) or _VOWELS[off])
            prev, after_vowel = None, True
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
