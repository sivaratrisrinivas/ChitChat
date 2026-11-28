"""ChitChat: speak the order, get the chit."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .config import STATIC_DIR, key_set
from .menu import get_menu
from .parser_rules import detect_language, parse
from .routes_api import router, ws_router
from .samples import load_samples
from .validate import check_ticket

log = logging.getLogger("chitchat")


def seed_board():
    """On first start, put 3 open sample tickets on the board so it isn't empty."""
    if db.count_orders():
        return
    for minutes_ago, sample in zip((9, 5, 2), list(load_samples().values())[:3]):
        ticket = check_ticket(parse(sample["transcript"], sample["table"]), sample["table"])
        if ticket["items"]:
            db.create_order(ticket["table"] or 1, ticket["items"], sample["transcript"],
                            detect_language(sample["transcript"]), "sample", db.now_iso(minutes_ago))


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_menu()
    seed_board()
    log.warning("ChitChat ready on :8000 (%s mode)", "live voice" if key_set() else "sample")
    yield


app = FastAPI(title="ChitChat", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(router)
app.include_router(ws_router)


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
