"""HTTP + WebSocket API (brief section 4.5)."""
from __future__ import annotations

import logging
from urllib.parse import quote

from fastapi import APIRouter, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from . import db
from .board import board
from .config import key_set
from .menu import get_menu
from .parsing import parse_transcript, readback_text
from .samples import load_samples, public
from .validate import OrderError, check_confirmed_order

router = APIRouter(prefix="/api")
log = logging.getLogger("chitchat.api")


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
    data = await audio.read()
    if not data:
        return err(400, "empty_audio", "No audio received. Hold the button while you speak.")
    if len(data) > 10_000_000:
        return err(413, "audio_too_large", "Keep each order under 30 seconds.")
    from .voice.stt import transcribe as stt
    try:
        result = await stt(data, audio.filename or "order.webm", audio.content_type or "audio/webm")
    except Exception as e:
        log.warning("speech-to-text failed: %s", e)
        return err(502, "stt_failed", "Speech-to-text is unavailable right now. Try again or replay a sample.")
    if not result["transcript"].strip():
        return err(422, "no_speech", "Didn't catch that. Hold the button and speak the order.")
    return result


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
    if key_set():
        from .voice.tts import synthesize
        try:
            wav = await synthesize(text, "en-IN")
            return Response(wav, media_type="audio/wav", headers={"X-Readback-Text": quote(text)})
        except Exception as e:
            log.warning("TTS failed, browser fallback: %s", e)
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
