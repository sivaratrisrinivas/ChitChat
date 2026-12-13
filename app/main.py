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
from .queue_commands import order_readback
from .routes_api import router, ws_router
from .samples import load_samples
from .validate import check_ticket

log = logging.getLogger("chitchat")


def seed_board():
    """On first start, put 2 open orders on the board so the cook sees a working queue."""
    if db.count_orders():
        return
    for minutes_ago, sample in zip((9, 4), list(load_samples().values())[:2]):
        ticket = check_ticket(parse(sample["transcript"], sample["table"]), sample["table"])
        if ticket["items"]:
            db.create_order(ticket["items"], table_no=ticket["table"], transcript=sample["transcript"],
                            language=detect_language(sample["transcript"]), source="sample",
                            created_at=db.now_iso(minutes_ago))
    seeded = db.list_active(2)
    for order in seeded:
        log.warning("seeded %s", order_readback(order))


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


@app.get("/talk", include_in_schema=False)
def talk():
    return _page("talk.html")


@app.get("/board", include_in_schema=False)
def board_page():
    return _page("board.html")


# The waiter/kitchen names from round 2 still resolve, so old links and screenshots work.
@app.get("/waiter", include_in_schema=False)
def waiter():
    return _page("talk.html")


@app.get("/kitchen", include_in_schema=False)
def kitchen():
    return _page("board.html")
