"""Sample orders in data/samples/<id>/: transcript.txt, ticket.json, meta.json, optional audio."""
from __future__ import annotations

import json
from functools import lru_cache

from .config import DATA_DIR

SAMPLES_DIR = DATA_DIR / "samples"
AUDIO_NAMES = ("audio.webm", "audio.wav", "audio.mp3", "audio.ogg", "audio.m4a")


@lru_cache(maxsize=1)
def load_samples() -> dict[str, dict]:
    out = {}
    if not SAMPLES_DIR.exists():
        return out
    for d in sorted(p for p in SAMPLES_DIR.iterdir() if p.is_dir()):
        try:
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            transcript = (d / "transcript.txt").read_text(encoding="utf-8").strip()
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        ticket_path = d / "ticket.json"
        audio = next((d / n for n in AUDIO_NAMES if (d / n).exists()), None)
        out[d.name] = {
            "id": d.name,
            "title": meta.get("title", d.name),
            "label": meta.get("label", "scripted" if audio is None else "recorded"),
            "language": meta.get("language", ""),
            "table": meta.get("table"),
            "transcript": transcript,
            "expected": json.loads(ticket_path.read_text(encoding="utf-8")) if ticket_path.exists() else None,
            "audio_path": str(audio) if audio else None,
            "audio_url": f"/api/samples/{d.name}/audio" if audio else None,
        }
    return out


def public(sample: dict) -> dict:
    return {k: v for k, v in sample.items() if k != "audio_path"}
