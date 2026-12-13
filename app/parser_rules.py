"""Rule-based order parser: the no-key fallback, and the safety net when an LLM fails.

It turns a code-mixed transcript such as
    "Table 4, do masala dosa, ek filter coffee, nahi, do filter coffee, ek vada no chutney"
into the fixed line-item schema, with no AI at all:

1. Tokenize, split into segments on commas and "and / aur / mattu / mariyu".
2. Turn each segment into events: QTY, ITEM, MOD (modifier), MARK (self-correction), UNK.
3. Walk the events, binding quantities to items (Hindi/English say "do dosa",
   Kannada, Tamil and Telugu often say "dose eradu" / "idli rendu") and applying
   corrections ("nahi, do", "illa, rendu", "kaadu, moodu").
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .menu import MATCH_THRESHOLD, get_menu, match_key, normalize
from .modifiers import KNOWN_MODIFIERS, merge_free_notes, note_key
from .translit import to_latin

# The note words worth cutting out of a word the speech-to-text glued together.
# Only the "how much" words and the one-slot notes: they are short, they are common,
# and they are the ones the speech-to-text runs into the dish next to.
_GLUED_NOTE_WORDS = ("oil", "ghee", "onion", "chutney", "sambar", "sugar", "spicy",
                     "butter", "sagu", "chakker", "chattani", "chutni", "chatni",
                     "tel", "tela", "ney", "gariyaada", "kaaram")
_GLUED_HOW_ALL = ("extra", "less", "no", "without", "kam", "kama", "kammi", "kadime",
                   "thotu", "takkuva", "kodim", "jyaada", "jyaadaa", "zyada", "hechchu",
                   "ekkuva", "kootu", "viriya", "nahi", "nahiin", "nahin", "beda",
                   "venam", "vendaam", "vaddu", "raadu", "thadimbe", "bina", "binaa")
_GLUED_ONE_SLOT = ("crispy", "soft", "parcel", "strong", "light", "hot", "cold")

# A word is only cut out of a glued word when the other half is a word we know, so
# "ExtraOil" is split but "Extraordinary" is left alone.
_GLUED_SPLIT_WORDS = tuple(dict.fromkeys(
    _GLUED_HOW_ALL + _GLUED_ONE_SLOT + _GLUED_NOTE_WORDS
))

# ---------------------------------------------------------------- vocabulary

NUMBERS_EN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
              "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
              "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
              "single": 1, "couple": 2}
NUMBERS_HI = {"ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
              "chhe": 6, "che": 6, "chhah": 6, "saat": 7, "sat": 7, "aath": 8, "nau": 9, "das": 10,
              "gyarah": 11, "barah": 12, "baarah": 12,
              "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7,
              "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12}
NUMBERS_KN = {"ondu": 1, "eradu": 2, "yeradu": 2, "mooru": 3, "muru": 3, "naalku": 4, "nalku": 4,
              "aidu": 5, "aydu": 5, "aaru": 6, "elu": 7, "yelu": 7, "entu": 8, "yentu": 8,
              "ombattu": 9, "hattu": 10, "hannondu": 11, "hanneradu": 12,
              "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8,
              "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10, "ಹನ್ನೊಂದು": 11, "ಹನ್ನೆರಡು": 12}
NUMBERS_TA = {"onnu": 1, "ondru": 1, "oru": 1, "rendu": 2, "irandu": 2, "moonu": 3, "munu": 3, "moondru": 3,
              "naalu": 4, "nalu": 4, "naangu": 4, "anju": 5, "ainthu": 5, "aaru": 6, "ezhu": 7, "yezhu": 7,
              "ettu": 8, "onbathu": 9, "ombodhu": 9, "pathu": 10, "paththu": 10, "padhinonnu": 11,
              "pannendu": 12, "panirendu": 12,
              "ஒன்று": 1, "ஒன்னு": 1, "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3,
              "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5, "ஆறு": 6, "ஏழு": 7, "எட்டு": 8,
              "ஒன்பது": 9, "பத்து": 10, "பதினொன்று": 11, "பன்னிரண்டு": 12}
NUMBERS_TE = {"okati": 1, "okka": 1, "oka": 1, "moodu": 3, "mudu": 3, "naalugu": 4, "nalugu": 4,
              "edu": 7, "yedu": 7, "enimidi": 8, "tommidi": 9, "padi": 10, "padakondu": 11,
              "ఒకటి": 1, "ఒక": 1, "ఒక్క": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6,
              "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "పదకొండు": 11, "పన్నెండు": 12}
# Telugu shares rendu (2), aidu (5), aaru (6) and pannendu (12) with the tables above.

# Self-correction markers: what comes next replaces the last line.
MARKERS = {"nahi", "nahin", "nai", "no", "illa", "alla", "sorry", "actually", "cancel", "wait",
           "beda", "nako", "hatao", "नहीं", "नही", "ಇಲ್ಲ", "ಅಲ್ಲ", "ಬೇಡ", "sorry,",
           "illai", "vendaam", "vendam", "venaam", "venam", "இல்ல", "இல்லை", "வேண்டாம்", "வேணாம்",
           "kaadu", "kadu", "ledu", "vaddu", "కాదు", "లేదు", "వద్దు"}
# Markers that, with nothing after them, remove the last line ("ek vada... cancel").
REMOVE_MARKERS = {"cancel", "beda", "hatao", "ಬೇಡ", "vendaam", "vendam", "venaam", "venam",
                  "வேண்டாம்", "வேணாம்", "vaddu", "వద్దు"}

# The notes a customer can ask for live in app/modifiers.py, one registry for every
# language. The parser only needs them as token tuples, longest first.
_MOD_TOKENS = sorted(((tuple(k.split()), v) for k, v in KNOWN_MODIFIERS.items()),
                     key=lambda kv: -len(kv[0]))
# Words that carry no order information.
FILLERS = {"table", "number", "plate", "plates", "piece", "pieces", "pcs", "cup", "cups", "glass", "glasses",
           "please", "pls", "and", "also", "then", "bhi", "aur", "mattu", "matte", "ge", "gu", "kodi", "kodu",
           "beku", "dijiye", "dijie", "lao", "laao", "lana", "chahiye", "bhaiya", "anna", "sir", "saar",
           "madam", "jaldi", "fast", "the", "a", "an", "of", "x", "times", "order", "for", "hai", "ko",
           "ಟೇಬಲ್", "ಪ್ಲೇಟ್", "ಮತ್ತು", "ಕೊಡಿ", "ಬೇಕು", "टेबल", "प्लेट", "और", "दीजिए", "लाओ", "भी",
           "kudunga", "kodunga", "venum", "vennum", "thambi", "ivvandi", "kavali", "babu", "more",
           "டேபிள்", "பிளேட்", "குடுங்க", "கொடுங்க", "வேணும்", "టేబుల్", "ప్లేట్", "ఇవ్వండి", "కావాలి"}
# Phrases removed before parsing ("de do" = "give", not "two").
STRIP_PHRASES = [r"\bde do\b", r"\bdedo\b", r"\bde dijiye\b", r"\bले आओ\b", r"\bदे दो\b", r"\bkodi saar\b"]
SEGMENT_WORDS = {"and", "aur", "mattu", "then", "phir", "ಮತ್ತು", "और", "फिर",
                 "appuram", "apram", "mariyu", "inka", "அப்புறம்", "மற்றும்", "మరియు", "ఇంకా"}
TABLE_WORDS = {"table", "ಟೇಬಲ್", "टेबल", "tebal", "tabel", "டேபிள்", "టేబుల్"}
# Words that join two notes on one dish: "less oil and extra chutney".
_NOTE_CONNECTORS = {"and", "with", "plus", "also", "aur", "ಮತ್ತು", "உம்", "மற்றும்",
                    "మరియు", "और", "matte", "mattu"}
# Languages that often put the number after the dish ("dose eradu", "idli rendu").
POSTFIX_LANGS = {"kn", "ta", "te"}


def number_value(tok: str) -> tuple[int, str] | None:
    """(value, language) for a quantity token, else None."""
    if tok.isdigit():
        return int(tok), "digit"
    for lang, table in (("en", NUMBERS_EN), ("hi", NUMBERS_HI), ("kn", NUMBERS_KN),
                        ("ta", NUMBERS_TA), ("te", NUMBERS_TE)):
        if tok in table:
            return table[tok], lang
    return None


# ---------------------------------------------------------------- events

@dataclass
class Event:
    kind: str            # QTY | ITEM | MOD | MARK | UNK | SEG
    value: object = None
    text: str = ""
    lang: str = ""
    tokens: list[str] = field(default_factory=list)   # the words of a MOD, for free text


def _split_glued(token: str) -> list[str]:
    """Split a word the speech-to-text glued together: "EXTRAOil" -> ["extra", "oil"].

    Speech-to-text sometimes runs a note into the dish after it ("Masala Dosa EXTRAOil")
    or the dish into the note before it ("extraOil masala dosa"). A note that is glued
    on is a note that is lost, so the known note words are cut out of the middle of a
    word. Only the note words are used, so a word that merely contains a dish name is
    left alone.
    """
    if len(token) < 5:
        return [token]
    # A word we already know is left alone: "chutney" must not be cut into
    # "chut" and "ney", because "ney" is the Tamil word for ghee.
    if token in _GLUED_SPLIT_WORDS or _looks_like_a_word(token):
        return [token]
    for word in _GLUED_SPLIT_WORDS:
        if word == token:
            continue
        # The note word sits at the start of the glued word: "EXTRAOil" -> "extra" + "Oil".
        if token.startswith(word):
            rest = token[len(word):]
            if rest and (rest in _GLUED_SPLIT_WORDS or _looks_like_a_word(rest)):
                return [word, rest]
        # The note word sits at the end: "MasalaDosaExtra" -> "MasalaDosa" + "extra".
        if token.endswith(word):
            rest = token[:-len(word)]
            if len(rest) >= 3 and (rest in _GLUED_SPLIT_WORDS or _looks_like_a_word(rest)):
                return [rest, word]
    return [token]


def _looks_like_a_word(text: str) -> bool:
    """True when a piece of text is a whole word we recognise, not a fragment.

    A letter or two is never a word: "a" fuzzy-matches "tea", and "chakkera" would
    then be cut into "chakker" and "a".
    """
    if len(text) < 3:
        return False
    return bool(get_menu().best_match(text)[0]) or text in _GLUED_SPLIT_WORDS


def _tokenize(transcript: str) -> tuple[list[list[str]], int | None]:
    text = (transcript or "").lower()
    for pat in STRIP_PHRASES:
        text = re.sub(pat, " ", text)
    text = re.sub(r"[,.;!?।|\n]+", " , ", text)
    raw = normalize(text.replace(",", " SEGBREAK ")).split()

    # Pull out "table 4" / "ಟೇಬಲ್ ನಂಬರ್ 4".
    table = None
    toks: list[str] = []
    i = 0
    while i < len(raw):
        if raw[i] in TABLE_WORDS:
            j = i + 1
            while j < len(raw) and raw[j] in {"number", "no", "ನಂಬರ್", "नंबर", "நம்பர்", "నంబర్", "segbreak"}:
                j += 1
            if j < len(raw) and (nv := number_value(raw[j])):
                table = table or nv[0]
                i = j + 1
                continue
        toks.append(raw[i])
        i += 1

    # Cut a note out of a word it was glued to.
    split: list[str] = []
    for t in toks:
        split.extend(_split_glued(t))
    toks = split

    segments, cur = [], []
    for t in toks:
        if t == "segbreak" or t in SEGMENT_WORDS:
            if cur:
                segments.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segments.append(cur)
    return segments, table


def _match_modifier(toks: list[str], i: int) -> tuple[str, int] | None:
    """A known note starting at i, with how many tokens it uses.

    The tokens are compared in their Latin spelling, so a Kannada or Telugu note is
    matched by the same rule as its English form.
    """
    latin = [note_key(t) for t in toks]
    for words, canon in _MOD_TOKENS:
        n = len(words)
        if n <= len(latin) and tuple(latin[i:i + n]) == words:
            return canon, n
    return None


def _note_run(toks: list[str], i: int, seen_item: bool = True) -> tuple[list[str], int]:
    """The whole note starting at i: every note it holds, and how many tokens it used.

    A note can be several words ("less oil"), and a dish can carry several notes
    ("less oil and extra chutney"). Anything we do not recognise is kept as free text
    on that dish, so an instruction is never quietly dropped.

    seen_item says whether a dish has already been named in this segment. Before one,
    an unknown word is an unknown dish, not a note.
    """
    run: list[str] = []
    free: list[str] = []
    used = 0
    # The run may only start at a word that is a known note, or at an unknown word that
    # a known note follows immediately ("very hot"). Starting it anywhere else would
    # swallow the next dish: "idli extra chutney" is a dish with a note, not a note.
    # A single unknown word on its own is also a note ("double cheese"), but only when
    # it is not a dish and not a number.
    starts_with_free = False
    if not _match_modifier(toks, i):
        if number_value(toks[i]) or _is_dish_word(toks[i]):
            return [], 0
        if i + 1 < len(toks) and _match_modifier(toks, i + 1):
            free.append(toks[i])
            starts_with_free = True
            used = 1
        elif seen_item and _free_text_note(toks, i):
            free.append(toks[i])
            starts_with_free = True
            used = 1
        else:
            return [], 0
    else:
        # A known note starts here: everything up to the next dish belongs to it.
        pass
    while i + used < len(toks):
        # A number word is never part of a note: "tea naalugu chakkera vaddu" is four
        # teas with no sugar, not a note called "naalugu".
        if number_value(toks[i + used]):
            break
        hit = _match_modifier(toks, i + used)
        if hit:
            canon, n = hit
            run.append(canon)
            used += n
            # A word between two notes ("and") is part of the note, not a new dish.
            if i + used < len(toks) and toks[i + used] in _NOTE_CONNECTORS:
                used += 1
            continue
        # An unknown word inside the run: free text on this dish.
        free.append(toks[i + used])
        used += 1
    # Free words that came before a known note belong with it ("very hot"); free words
    # after it stand alone ("extra butter, no lid").
    if free and run and starts_with_free:
        merged = merge_free_notes(free[:1] + run + free[1:])
    elif free:
        merged = merge_free_notes(run + [" ".join(free)])
    else:
        merged = merge_free_notes(run)
    return merged, used


def _is_dish_word(word: str) -> bool:
    """True when the word is a dish on the menu, so it must never be read as a note."""
    item_id, score = get_menu().best_match(word)
    return bool(item_id) and score >= MATCH_THRESHOLD


def _free_text_note(toks: list[str], i: int) -> bool:
    """True when an unknown word starts a note we do not know ("double cheese").

    Two unknown words in a row, neither of them a dish, a number or a command, read as
    one instruction the cook gave. A single unknown word is left alone: it is far more
    likely to be an unknown dish that the tap-to-fix picker should offer.

    This is only ever used after an item has been matched. Before one, an unknown word
    is an unknown dish ("pav bhaji"), not a note.
    """
    if i + 1 >= len(toks):
        return False
    nxt = toks[i + 1]
    if number_value(nxt) or _is_dish_word(nxt):
        return False
    if nxt in MARKERS or _match_modifier(toks, i + 1):
        return False
    return True


def _match_item(toks: list[str], i: int) -> tuple[str, int, float] | None:
    """Best item for a window of 1-4 tokens starting at i. Longer wins ties."""
    menu = get_menu()
    best = None
    for n in range(1, 5):
        window = toks[i:i + n]
        if len(window) < n or any(number_value(w) or w in MARKERS for w in window[1:]):
            break
        phrase = " ".join(window)
        if n == 1 and len(match_key(phrase)) < 3:     # script words count by sound: "டீ" = "tii"
            continue
        item_id, score = menu.best_match(phrase)
        if item_id and score >= MATCH_THRESHOLD and (best is None or score >= best[2]):
            best = (item_id, n, score)
    return best


def _segment_events(toks: list[str]) -> list[Event]:
    events: list[Event] = []
    unk: list[str] = []

    def flush():
        if unk:
            events.append(Event("UNK", text=" ".join(unk)))
            unk.clear()

    i = 0
    seen_item = False          # a note can only be free text after a dish has been named
    while i < len(toks):
        tok = toks[i]
        if nv := number_value(tok):
            flush(); events.append(Event("QTY", nv[0], tok, nv[1])); i += 1; continue
        # A note is tried before a marker and before a dish: "no chutney" is a note,
        # not the correction "no" followed by the dish "chutney".
        notes, used = _note_run(toks, i, seen_item)
        if notes:
            flush()
            events.append(Event("MOD", list(notes), " ".join(toks[i:i + used])))
            i += used
            continue
        if tok in MARKERS:
            flush(); events.append(Event("MARK", tok, tok)); i += 1; continue
        if hit := _match_item(toks, i):
            flush()
            events.append(Event("ITEM", hit[0], " ".join(toks[i:i + hit[1]])))
            i += hit[1]
            seen_item = True
            continue
        if tok in FILLERS:
            i += 1; continue
        unk.append(tok); i += 1
    flush()
    # An unknown word right before a dish word is part of one dish name the menu doesn't have
    # ("paneer dosa"), so the pair is one red line, not a red "paneer" plus a plain dosa.
    merged: list[Event] = []
    for ev in events:
        if ev.kind == "ITEM" and merged and merged[-1].kind == "UNK":
            merged[-1] = Event("UNK", text=f"{merged[-1].text} {ev.text}")
        else:
            merged.append(ev)
    return merged


# ---------------------------------------------------------------- binding

@dataclass
class Line:
    item_id: str
    heard_as: str
    qty: int = 1
    explicit: bool = False
    modifiers: list[str] = field(default_factory=list)
    segment: int = 0


def parse(transcript: str, table: int | None = None) -> dict:
    menu = get_menu()
    segments, spoken_table = _tokenize(transcript)
    lines: list[Line] = []
    unmatched: list[dict] = []
    corrections: list[str] = []
    unknown: list[str] = []            # words the rules could not place anywhere

    pending_qty: tuple[int, str] | None = None
    pending_mods: list[str] = []
    correction: str | None = None      # marker text while a correction is pending
    correction_used = False

    def name(item_id):
        return menu.get(item_id).name.lower()

    def apply_qty_to_last(qty: int, said: str):
        last = lines[-1]
        if last.qty != qty:
            corrections.append(f"changed {name(last.item_id)} qty {last.qty} -> {qty} (speaker said '{said}')")
        last.qty, last.explicit = qty, True

    for seg_no, toks in enumerate(segments):
        events = _segment_events(toks)
        last_in_seg: Line | None = None
        for k, ev in enumerate(events):
            nxt = next((e for e in events[k + 1:] if e.kind != "MOD"), None)

            if ev.kind == "MARK":
                if lines:
                    correction, correction_used = ev.text, False
                continue

            if ev.kind == "QTY":
                q = ev.value
                postfix = (ev.lang in POSTFIX_LANGS and last_in_seg is not None and not last_in_seg.explicit)
                if nxt and nxt.kind in ("ITEM", "UNK") and not postfix:
                    pending_qty = (q, ev.text)
                elif correction and lines:
                    apply_qty_to_last(q, f"{correction}, {ev.text}")
                    correction, correction_used = None, True
                elif last_in_seg is not None and not last_in_seg.explicit:
                    last_in_seg.qty, last_in_seg.explicit = q, True
                else:
                    pending_qty = (q, ev.text)
                continue

            if ev.kind == "MOD":
                # A note belongs to the dish it was said after. If the next thing said
                # is another dish, the note goes to the one before it, not to that one.
                target = last_in_seg or (lines[-1] if lines and not (nxt and nxt.kind == "ITEM") else None)
                notes = ev.value if isinstance(ev.value, list) else [ev.value]
                if target is not None:
                    for note in notes:
                        if note not in target.modifiers:
                            target.modifiers.append(note)
                else:
                    pending_mods.extend(notes)
                continue

            if ev.kind == "ITEM":
                qty = pending_qty[0] if pending_qty else None
                if correction and lines:
                    last = lines[-1]
                    said = f"{correction}, {(pending_qty[1] + ' ') if pending_qty else ''}{ev.text}"
                    if ev.value == last.item_id:
                        if qty is not None:
                            apply_qty_to_last(qty, said)
                    else:
                        corrections.append(f"replaced {name(last.item_id)} with {name(ev.value)} (speaker said '{said}')")
                        last.item_id, last.heard_as = ev.value, ev.text
                        if qty is not None:
                            last.qty, last.explicit = qty, True
                    last.segment = seg_no
                    last_in_seg = last
                    correction, correction_used = None, True
                else:
                    line = Line(ev.value, ev.text, qty or 1, qty is not None, list(pending_mods), seg_no)
                    lines.append(line)
                    last_in_seg = line
                pending_qty, pending_mods = None, []
                continue

            if ev.kind == "UNK":
                whole_segment = all(e.kind in ("UNK", "MOD") for e in events)
                if pending_qty or whole_segment:
                    qty = pending_qty[0] if pending_qty else 1
                    if correction and lines:
                        dropped = lines.pop()
                        corrections.append(f"replaced {name(dropped.item_id)} with '{ev.text}' (speaker said '{correction}')")
                        correction, correction_used = None, True
                    unmatched.append({"heard_as": ev.text, "qty": qty})
                    pending_qty = None
                else:
                    unknown.append(ev.text)
                continue

    if correction and not correction_used and lines and correction in REMOVE_MARKERS:
        dropped = lines.pop()
        corrections.append(f"removed {name(dropped.item_id)} (speaker said '{correction}')")

    return {
        "table": spoken_table or table,
        "items": [{"item_id": l.item_id, "heard_as": l.heard_as, "qty": l.qty, "modifiers": l.modifiers}
                  for l in lines],
        "unmatched": unmatched,
        "corrections": corrections,
        "unknown": unknown,
    }


def detect_language(transcript: str) -> str:
    """Rough language tag for storage: kn, ta, te, hi, en or a '+' mix."""
    t = transcript or ""
    toks = set(normalize(t).split())
    langs = set()
    if re.search(r"[ಀ-೿]", t) or toks & (set(NUMBERS_KN) | {"beda", "kodi", "beku", "mattu"}):
        langs.add("kn")
    if re.search(r"[஀-௿]", t) or toks & ({"onnu", "oru", "moonu", "naalu", "anju", "vendaam", "vendam",
                                           "kudunga", "venum", "illai", "pathu"}):
        langs.add("ta")
    if re.search(r"[ఀ-౿]", t) or toks & ({"okati", "okka", "moodu", "naalugu", "vaddu", "kaadu", "ivvandi",
                                           "kavali", "mariyu"}):
        langs.add("te")
    if re.search(r"[ऀ-ॿ]", t) or toks & ({k for k in NUMBERS_HI if k.isascii()} | {"nahi", "aur", "chahiye"}):
        langs.add("hi")
    if re.search(r"[a-zA-Z]", t):
        langs.add("en")
    return "+".join(sorted(langs)) or "en"
