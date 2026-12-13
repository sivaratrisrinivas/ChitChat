"""Runtime configuration. Every value has a default so the app starts with no .env."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
DATA_DIR = ROOT / "data"
DB_PATH = Path(os.getenv("CHITCHAT_DB", str(ROOT / "chitchat.db")))


def load_dotenv(path: Path | None = None) -> None:
    """Read KEY=value lines from .env into the environment, without overriding what is set.

    Docker Compose passes .env in through env_file, but a plain local run
    (`python -m uvicorn app.main:app`) gets nothing, so live voice would silently be off.
    Values already in the environment always win.
    """
    env_file = path or ROOT / ".env"
    try:
        text = env_file.read_text(encoding="utf-8")
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and value and not os.environ.get(key):
            os.environ[key] = value


load_dotenv()


def sarvam_key() -> str:
    return os.getenv("SARVAM_API_KEY", "").strip()


def key_set() -> bool:
    return bool(sarvam_key())
