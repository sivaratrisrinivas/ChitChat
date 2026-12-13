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

# A shared venue network (500 teams) is slow. Eight seconds, then we give up and say so,
# rather than leaving the cook holding a button that never answers.
TIMEOUT = 8.0

log = logging.getLogger("chitchat.sarvam")


class SarvamError(RuntimeError):
    def __init__(self, where: str, status: int | None, detail: str):
        super().__init__(f"{where} failed ({status}): {detail[:300]}")
        self.where, self.status, self.detail = where, status, detail

    @property
    def timed_out(self) -> bool:
        return self.status is None


def headers() -> dict:
    return {"api-subscription-key": sarvam_key()}


async def post(where: str, url: str, timeout: float | None = None, **kwargs) -> dict:
    try:
        async with httpx.AsyncClient(timeout=timeout or TIMEOUT) as client:
            r = await client.post(url, headers=headers(), **kwargs)
    except httpx.TimeoutException as e:
        raise SarvamError(where, None, f"timed out after {timeout or TIMEOUT:.0f}s") from e
    except httpx.HTTPError as e:
        raise SarvamError(where, None, repr(e)) from e
    if r.status_code >= 400:
        raise SarvamError(where, r.status_code, r.text)
    try:
        return r.json()
    except ValueError as e:
        raise SarvamError(where, r.status_code, "reply was not JSON") from e
