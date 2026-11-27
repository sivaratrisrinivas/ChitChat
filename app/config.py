"""Runtime configuration. Every value has a default so the app starts with no .env."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
DATA_DIR = ROOT / "data"
DB_PATH = Path(os.getenv("CHITCHAT_DB", str(ROOT / "chitchat.db")))


def sarvam_key() -> str:
    return os.getenv("SARVAM_API_KEY", "").strip()


def key_set() -> bool:
    return bool(sarvam_key())
