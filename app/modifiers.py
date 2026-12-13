"""Customisations per item: the notes said right after a dish.

    "one masala dosa less oil, two idli extra chutney, one vada parcel"

Each note belongs to the dish it follows, never to the next one. Known notes
("less oil", "extra chutney", "parcel") are matched by rule, in the languages the
shop hears. A note we do not know is kept as free text on that item, because
a dropped instruction is a wrong dish.

The rules are plain code, not the model: the same words must always mean the same
thing, and "less oil" must never land on the wrong dish.
"""
from __future__ import annotations

import re

from .menu import normalize
from .translit import to_latin

# ---------------------------------------------------------------- the words

# Each note is two slots: a "how much" word and a "what" word, in every language the
# shop hears. Each language spells the same idea differently, so the words for one idea
# are collected here and every combination of them is understood.
LESS = ["less", "kam", "kama", "kammi", "kadime", "thotu", "takkuva", "kodim",
        "kuraivu", "kuraiya", "kuududal"]
EXTRA = ["extra", "jaasti", "jyaadaa", "zyada", "hechchu", "ekkuva", "kootu", "viriya",
         "kuududal", "jyaada"]
NO = ["no", "nahi", "nahiin", "nahin", "beda", "venam", "vendaam", "vaddu", "raadu",
      "thadimbe", "without", "bina", "binaa"]

ONION = ["onion", "eerulli", "iirulli", "eerulliradhu", "pyaaz", "pyaaja", "pyaz",
         "ullipaya", "ullipayalu", "vengayam", "irulli"]
CHUTNEY = ["chutney", "chutni", "chatni", "chatnii", "chatanii", "chattani", "sadni"]
SAMBAR = ["sambar", "sambhar", "saanbaar"]
SPICY = ["spicy", "teekha", "tiikhaa", "khaara", "kaaram", "kaaran"]
GHEE = ["ghee", "ghii", "enne", "ney", "niyya"]
BUTTER = ["butter", "putter"]
SAGU = ["sagu", "saagu"]
# Kannada and Tamil use one word for both oil and ghee (ಎಣ್ಣೆ / எண்ணெய்), so that word
# sits in both lists and the other word settles it: "less enne" is oil, "extra enne" is
# ghee. See AMBIGUOUS_BY_HOW.
OIL = ["oil", "tel", "tela", "taila", "nuune", "thenna", "enney"]
SUGAR = ["sugar", "cheeni", "chiinii", "sakkare", "sakkarai", "sarkkarai", "chakkera"]
PARCEL = ["parcel", "parcels", "parsel", "parsil", "paarsel", "paarsal", "pack", "takeaway"]
SOFT = ["soft", "mridu", "mrudu", "narama"]
CRISPY = ["crispy", "tikkiri", "gariyaada", "krispii", "kurakuraa"]

# Two-slot notes: (the kitchen's name, how-much words, what words).
_TWO_SLOT = [
    ("less oil", LESS, OIL),
    ("extra oil", EXTRA, OIL),
    ("no onion", NO, ONION),
    ("extra chutney", EXTRA, CHUTNEY),
    ("no chutney", NO, CHUTNEY),
    ("extra sambar", EXTRA, SAMBAR),
    ("less spicy", LESS, SPICY),
    ("extra spicy", EXTRA, SPICY),
    ("extra ghee", EXTRA, GHEE),
    ("extra butter", EXTRA, BUTTER),
    ("extra sagu", EXTRA, SAGU),
    ("no sugar", NO, SUGAR),
    ("less sugar", LESS, SUGAR),
]

# One-slot notes: (the kitchen's name, the words for it).
_ONE_SLOT = [
    ("crispy", CRISPY),
    ("soft", SOFT),
    ("parcel", PARCEL),
    ("strong", ["strong", "thoothu"]),
    ("light", ["light"]),
    ("hot", ["hot", "usna"]),
    ("cold", ["cold", "thala"]),
    ("no ice", ["no ice"]),
    ("by two", ["by two"]),
    ("take away", ["take away"]),
]

# Kannada and Tamil use one word for both oil and ghee, so the same word means two
# things depending on the other word: "less enne" is oil, because nobody asks for less
# ghee, and "extra enne" is ghee, which is how it is actually ordered. These settle it.
AMBIGUOUS_BY_HOW = {
    ("less", "enne"): "less oil",
    ("kam", "enne"): "less oil",
    ("kama", "enne"): "less oil",
    ("kammi", "enne"): "less oil",
    ("kadime", "enne"): "less oil",
    ("takkuva", "enne"): "less oil",
    ("thotu", "enne"): "less oil",
    ("extra", "enne"): "extra ghee",
    ("jaasti", "enne"): "extra ghee",
    ("jyaadaa", "enne"): "extra ghee",
    ("hechchu", "enne"): "extra ghee",
    ("ekkuva", "enne"): "extra ghee",
}


def _build_registry() -> dict[str, str]:
    """Every combination of the words above, so one rule covers all four languages.

    Both word orders are kept: English says "less oil" and Kannada says the oil word
    first ("ಎಣ್ಣೆ ಕಡಿಮೆ"), so "enne kadime" and "kadime enne" must both be understood.
    """
    table: dict[str, str] = {}
    for canon, how, what in _TWO_SLOT:
        for a in how:
            for b in what:
                table[f"{a} {b}"] = canon
                table[f"{b} {a}"] = canon
    for canon, words in _ONE_SLOT:
        for w in words:
            table.setdefault(w, canon)
    # The word that means both oil and ghee: it sits in neither list on its own, so
    # both readings are added here and the other word settles which one it is.
    for (how, word), canon in AMBIGUOUS_BY_HOW.items():
        table[f"{how} {word}"] = canon
        table[f"{word} {how}"] = canon
    # "less chutney" and "extra sambar": a how-word in front of something the cook can
    # ask for. The brief lists a few of these by name, but a cook says them about
    # anything on the menu, so the rule covers every one of them.
    for how_words, canon_how in ((LESS, "less"), (EXTRA, "extra"), (NO, "no")):
        for how in how_words:
            for thing in _menu_things():
                table.setdefault(f"{how} {thing}", f"{canon_how} {thing}")
                table.setdefault(f"{thing} {how}", f"{canon_how} {thing}")
    return table


def _menu_things() -> list[str]:
    """The things a cook can ask for less of, more of, or none of."""
    things: list[str] = []
    for group in (ONION, CHUTNEY, SAMBAR, SPICY, SUGAR, OIL, GHEE, BUTTER, SAGU):
        things.extend(group)
    return things


KNOWN_MODIFIERS: dict[str, str] = _build_registry()

# Words that introduce a note but carry no note of their own.
_INTRO_WORDS = {"please", "pls", "and", "with", "but", "saar", "sir", "bhaiya", "anda",
                "ಮತ್ತು", "உம்", "మరియు", "और", "vangi", "vandu", "vaali", "matte"}

# Words that must never start a note: they are corrections, commands or quantity words.
_NOT_A_NOTE = {"nahi", "nahin", "nai", "no", "illa", "alla", "sorry", "actually", "cancel",
               "wait", "beda", "nako", "hatao", "ready", "done", "next", "repeat", "one",
               "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"}

_MOD_TOKENS = sorted(KNOWN_MODIFIERS.items(), key=lambda kv: -len(kv[0].split()))


def _norm(text: str) -> str:
    """One Latin spelling for matching, whatever script the words came in."""
    return to_latin(normalize(text))


def note_key(word: str) -> str:
    """The matching spelling of one word. Public: the parser uses the same one."""
    return _norm(word)


def known_modifier(phrase: str) -> str | None:
    """The kitchen's name for a note we recognise, or None if we do not know it."""
    key = _norm(phrase)
    if not key:
        return None
    resolved = _resolve(key)
    if resolved:
        return resolved
    # A note with a filler word in front: "please less oil", "and parcel".
    words = key.split()
    for cut in range(1, len(words)):
        head = " ".join(words[cut:])
        resolved = _resolve(head)
        if resolved:
            return resolved
    return None


def _resolve(key: str) -> str | None:
    """The note for a phrase, settling the one word that means two things."""
    if key in KNOWN_MODIFIERS:
        canon = KNOWN_MODIFIERS[key]
        # "enne kadime" is oil and "enne hechchu" is ghee; the registry already holds
        # the right one, but a single ambiguous word alone needs the other word.
        if canon in ("less oil", "extra ghee"):
            words = key.split()
            for a in words:
                for b in words:
                    if a == b:
                        continue
                    fix = AMBIGUOUS_BY_HOW.get((a, b))
                    if fix:
                        return fix
        return canon
    return None


def _split_note(tokens: list[str]) -> tuple[str | None, list[str]]:
    """Split a run of tokens into (known note, leftover tokens).

    "less oil" is one known note. "no onion" is one. "less oil extra ghee" is "less oil"
    and then "extra ghee", not a leftover.
    """
    latin = [note_key(t) for t in tokens]
    for words, canon in _MOD_TOKENS:
        n = len(words)
        if n <= len(latin) and tuple(latin[:n]) == words:
            return canon, tokens[n:]
    return None, tokens


def parse_note(tokens: list[str]) -> list[str]:
    """Turn a run of note words into an ordered list of notes.

    A known note comes back in the kitchen's words ("less oil"). A note we do not know
    is kept as the words that were said, never dropped: the cook said it, so the kitchen
    has to see it.
    """
    out: list[str] = []
    pending = list(tokens)
    while pending:
        canon, leftover = _split_note(pending)
        if canon:
            out.append(canon)
            pending = leftover
            continue
        word = pending[0]
        if word in _INTRO_WORDS:
            pending = pending[1:]
            continue
        out.append(word)
        pending = pending[1:]
    return out


def merge_free_notes(notes: list[str]) -> list[str]:
    """Join the free-text notes back into one phrase each.

    "very hot" is one instruction the cook said, not two, so it stays as one line.
    A free word that came before a known note is kept next to it.
    """
    known = set(KNOWN_MODIFIERS.values())
    out: list[str] = []
    free_run: list[str] = []
    for note in notes:
        if note in known:
            if free_run:
                # The free words belong with this note: "very hot" is one instruction.
                out.append(" ".join(free_run + [note]))
                free_run = []
            elif note not in out:
                out.append(note)
        else:
            free_run.append(note)
    if free_run:
        out.append(" ".join(free_run))
    return out


def free_note(text: str) -> str:
    """A free-text note, cleaned up for the kitchen: "extra  cheese" -> "extra cheese"."""
    text = re.sub(r"\s+", " ", (text or "").strip())
    return text[:60]
