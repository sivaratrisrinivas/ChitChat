"""HTTP + WebSocket API (brief section 4.5)."""
from __future__ import annotations

from fastapi import APIRouter, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import db
from .board import board
from .config import key_set
from .menu import get_menu
from .parsing import parse_transcript, readback_text
from .samples import load_samples, public
from .validate import OrderError, check_confirmed_order

router = APIRouter(prefix="/api")


def err(status: int, code: str, detail: str = "") -> JSONResponse:
    return JSONResponse({"error": code, "detail": detail}, status_code=status)


@router.get("/status")
def status():
    return {"key_set": key_set(), "mode": "live" if key_set() else "sample"}


@router.get("/menu")
def menu():
    return get_menu().public()


# ------------------------------------------------------------------ voice

@router.post("/transcribe")
async def transcribe(audio: UploadFile = File(...)):
    if not key_set():
        return err(400, "key_not_set", "Set SARVAM_API_KEY in .env for live voice. Sample mode works without it.")
    return err(501, "not_implemented", "Live speech-to-text arrives in the next build step.")


class ParseBody(BaseModel):
    transcript: str = Field(..., max_length=2000)
    table: int | None = Field(None, ge=1, le=99)


@router.post("/parse")
async def parse(body: ParseBody):
    return await parse_transcript(body.transcript, body.table)


class ReadbackBody(BaseModel):
    order: dict


@router.post("/readback")
async def readback(body: ReadbackBody):
    order = body.order or {}
    items = [i for i in order.get("items", []) if i.get("item_id") in get_menu().items]
    text = readback_text(order.get("table"), items)
    return {"fallback": "browser_tts", "text": text, "lang": "en-IN"}


# ------------------------------------------------------------------ orders

class NewOrder(BaseModel):
    table: int = Field(..., ge=1, le=99)
    items: list[dict]
    transcript: str = ""
    language: str = ""
    source: str = "voice"


@router.post("/orders", status_code=201)
async def create_order(body: NewOrder):
    try:
        lines = check_confirmed_order(body.model_dump())
    except OrderError as e:
        return err(422, "invalid_order", str(e))
    source = body.source if body.source in ("voice", "sample") else "voice"
    order = db.create_order(body.table, lines, body.transcript[:2000], body.language[:20], source)
    await board.broadcast({"type": "order_created", "order": order})
    return order


class StatusBody(BaseModel):
    status: str


@router.patch("/orders/{order_id}")
async def update_order(order_id: int, body: StatusBody):
    if body.status not in ("open", "done", "billed"):
        return err(422, "invalid_status", "status must be open, done or billed")
    order = db.set_status(order_id, body.status)
    if not order:
        return err(404, "not_found")
    await board.broadcast({"type": "order_updated", "order": order})
    return order


@router.get("/orders")
def list_orders(status: str | None = None, limit: int = 100):
    if status and status not in ("open", "done", "billed"):
        return err(422, "invalid_status")
    return db.list_orders(status, min(max(limit, 1), 500))


# ------------------------------------------------------------------ samples

@router.get("/samples")
def samples():
    return [public(s) for s in load_samples().values()]


@router.post("/samples/{sample_id}/replay")
def replay(sample_id: str):
    s = load_samples().get(sample_id)
    if not s:
        return err(404, "not_found")
    return public(s)


@router.get("/samples/{sample_id}/audio")
def sample_audio(sample_id: str):
    s = load_samples().get(sample_id)
    if not s or not s["audio_path"]:
        return err(404, "no_audio")
    return FileResponse(s["audio_path"])


# ------------------------------------------------------------------ board

ws_router = APIRouter()


@ws_router.websocket("/ws/board")
async def ws_board(ws: WebSocket):
    await board.connect(ws)
    try:
        await ws.send_json({"type": "snapshot", "open": db.list_orders("open"), "done": db.list_orders("done", 10)})
        while True:
            await ws.receive_text()     # keepalive pings from the client
    except WebSocketDisconnect:
        pass
    finally:
        await board.disconnect(ws)
