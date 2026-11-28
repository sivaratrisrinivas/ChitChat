"""Readback audio with Sarvam Bulbul. Returns WAV bytes."""
from __future__ import annotations

import base64

from .sarvam import TTS_MODEL, TTS_URL, SarvamError, post

# Persona IDs are tied to a language (docs.sarvam.ai voices catalog).
SPEAKERS = {"en-IN": "simran_en_customer", "hi-IN": "simran_hi_assistant", "kn-IN": "chaitra_kn_conversation"}


async def synthesize(text: str, language_code: str = "en-IN") -> bytes:
    lang = language_code if language_code in SPEAKERS else "en-IN"
    data = await post("tts", TTS_URL, timeout=30, json={
        "text": text[:2500],
        "language_code": lang,
        "model": TTS_MODEL,
        "speaker": SPEAKERS[lang],
        "pace": 1.0,
    })
    audios = data.get("audios") or []
    if not audios:
        raise SarvamError("tts", 200, "no audio in reply")
    return base64.b64decode(audios[0])
