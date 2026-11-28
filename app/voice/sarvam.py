"""Thin Sarvam HTTP client. Endpoints and models checked against docs.sarvam.ai on 2026-11-28."""
from __future__ import annotations

import logging

import httpx

from ..config import sarvam_key

BASE = "https://api.sarvam.ai"
DICTATE_URL = f"{BASE}/v2/dictate"
STT_URL = f"{BASE}/speech-to-text"
CHAT_URL = f"{BASE}/v1/chat/completions"
TTS_URL = f"{BASE}/text-to-speech"

STT_MODEL = "saaras:v4"
CHAT_MODEL = "sarvam-105b"
TTS_MODEL = "bulbul:v4-flash"

log = logging.getLogger("chitchat.sarvam")


class SarvamError(RuntimeError):
    def __init__(self, where: str, status: int | None, detail: str):
        super().__init__(f"{where} failed ({status}): {detail[:300]}")
        self.where, self.status, self.detail = where, status, detail


def headers() -> dict:
    return {"api-subscription-key": sarvam_key()}


async def post(where: str, url: str, timeout: float, **kwargs) -> dict:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(url, headers=headers(), **kwargs)
    except httpx.HTTPError as e:
        raise SarvamError(where, None, repr(e)) from e
    if r.status_code >= 400:
        raise SarvamError(where, r.status_code, r.text)
    return r.json()
