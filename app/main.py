"""ChitChat: speak the order, get the chit."""
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import STATIC_DIR, key_set

app = FastAPI(title="ChitChat", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _page(name: str) -> FileResponse:
    return FileResponse(STATIC_DIR / name, headers={"Cache-Control": "no-cache"})


@app.get("/", include_in_schema=False)
def landing():
    return _page("index.html")


@app.get("/waiter", include_in_schema=False)
def waiter():
    return _page("waiter.html")


@app.get("/kitchen", include_in_schema=False)
def kitchen():
    return _page("kitchen.html")


@app.get("/api/status")
def status():
    """Tells the UI whether live voice is available."""
    return {"key_set": key_set(), "mode": "live" if key_set() else "sample"}
