"""Speech-to-text. Sarvam Dictate first (menu as vocabulary), Saaras v4 as fallback."""
from __future__ import annotations

import json
from functools import lru_cache

from ..menu import get_menu
from .sarvam import DICTATE_URL, STT_MODEL, STT_URL, SarvamError, log, post


@lru_cache(maxsize=1)
def menu_vocabulary() -> str:
    """Dictate vocabulary: one entry per menu item. A sounds_like spelling may not
    appear on two entries, so shared spellings are dropped."""
    menu = get_menu()
    seen: dict[str, int] = {}
    for item in menu.items.values():
        for s in item.sounds_like:
            seen[s.lower()] = seen.get(s.lower(), 0) + 1
    vocab = []
    for item in menu.items.values():
        word = item.name.split(" (")[0]
        sounds = [s for s in dict.fromkeys(item.sounds_like)
                  if seen[s.lower()] == 1 and s.lower() != word.lower()][:5]   # API limit: 5
        vocab.append({"word": word, "sounds_like": sounds,
                      "description": f"{item.category.replace('_', ' ')} on a South Indian restaurant menu"})
    # Self-correction words, so "nahi, do" survives recognition.
    vocab.append({"word": "nahi", "sounds_like": ["nahin", "nai"],
                  "description": "Hindi for 'no'; the cook is correcting the previous dish or quantity"})
    vocab.append({"word": "illa", "sounds_like": ["ila", "இல்ல"],
                  "description": "Kannada or Tamil for 'no'; the cook is correcting the previous dish or quantity"})
    vocab.append({"word": "kaadu", "sounds_like": ["kadu", "కాదు"],
                  "description": "Telugu for 'no'; the cook is correcting the previous dish or quantity"})
    vocab.append({"word": "vaddu", "sounds_like": ["vadhu", "వద్దు"],
                  "description": "Telugu for 'don't want'; removes the previous dish or is part of a note"})
    vocab.append({"word": "vendaam", "sounds_like": ["vendam", "வேண்டாம்"],
                  "description": "Tamil for 'don't want'; removes the previous dish or is part of a note"})
    return json.dumps(vocab, ensure_ascii=False)


@lru_cache(maxsize=1)
def menu_keyterms() -> str:
    """Saaras v4 keyterms: at most 50 terms of 64 chars."""
    names = [i.name.split(" (")[0] for i in get_menu().items.values()]
    return json.dumps(names[:50], ensure_ascii=False)


async def dictate(audio: bytes, filename: str, content_type: str) -> dict:
    data = await post("dictate", DICTATE_URL, files={"file": (filename, audio, content_type)}, data={
        "language_code": "auto",
        "mode": "codemix",
        "vocabulary": menu_vocabulary(),
        "context": json.dumps({"text": "The owner of a South Indian dosa shop speaking a food order "
                                       "in Kannada, Tamil, Telugu, Hindi and English. Quantities, dish names, "
                                       "and changes like 'nahi, do', 'illa, rendu' or 'kaadu, moodu'."}),
    })
    # Sarvam sends two texts: "transcript" is the raw speech, and "text" is the same
    # speech with punctuation and spacing put in. "Masala DosaExtra OIL" becomes
    # "Masala Dosa, extra oil.", which is the difference between a dish with a note and
    # a dish the parser cannot place. We parse the clean one.
    clean = (data.get("text") or "").strip()
    raw = (data.get("transcript") or "").strip()
    return {
        "transcript": clean or raw,
        "raw_transcript": raw,
        "clean_text": clean,
        "language": data.get("language_code") or "",
        "engine": "sarvam-dictate",
        "vocab_fixes": data.get("corrections") or [],
        "degraded": data.get("degraded"),
    }


async def saaras(audio: bytes, filename: str, content_type: str) -> dict:
    data = await post("speech-to-text", STT_URL, files={"file": (filename, audio, content_type)}, data={
        "model": STT_MODEL,
        "mode": "codemix",
        "language_code": "unknown",
        "keyterms": menu_keyterms(),
    })
    return {
        "transcript": data.get("transcript") or "",
        "clean_text": "",
        "language": data.get("language_code") or "",
        "engine": STT_MODEL,
        "vocab_fixes": [],
        "degraded": None,
    }


async def transcribe(audio: bytes, filename: str = "order.webm", content_type: str = "audio/webm") -> dict:
    try:
        return await dictate(audio, filename, content_type)
    except SarvamError as e:
        log.warning("Dictate failed, falling back to %s: %s", STT_MODEL, e)
        return await saaras(audio, filename, content_type)
