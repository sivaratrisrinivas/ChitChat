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
from .queue_commands import order_readback, parse_command, ready_announcement, spoken_number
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
    from .voice.sarvam import SarvamError
    from .voice.stt import transcribe as stt
    try:
        result = await stt(data, audio.filename or "order.webm", audio.content_type or "audio/webm")
    except SarvamError as e:
        log.warning("speech-to-text failed: %s", e)
        if e.timed_out:
            return err(504, "stt_timeout", "Network slow. Say again.")
        return err(502, "stt_failed", "Speech-to-text is unavailable right now. Try again or replay a sample.")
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


class SpeakBody(BaseModel):
    """Text to say aloud (the queue's number call), with a screen-reader fallback."""
    text: str = Field(..., max_length=400)
    lang: str = "en-IN"


@router.post("/speak")
async def speak(body: SpeakBody):
    """Sarvam TTS, or a plain JSON fallback the browser speaks itself. Never an error:
    the caller gets something to say either way."""
    text = body.text.strip()
    if not text:
        # Nothing to say is not a crash: it is something the cook hears.
        return {"fallback": "browser_tts", "text": "Nothing to say.", "lang": body.lang}
    if key_set():
        from .voice.tts import synthesize
        try:
            wav = await synthesize(text, body.lang)
            return Response(wav, media_type="audio/wav",
                            headers={"X-Readback-Text": quote(text), "Cache-Control": "no-store"})
        except Exception as e:
            log.warning("Speak failed, browser fallback: %s", e)
    return {"fallback": "browser_tts", "text": text, "lang": body.lang}


# ------------------------------------------------------------------ orders

class NewOrder(BaseModel):
    # The table is optional now: a dosa shop with one shared table has no tables to name.
    table: int | None = Field(None, ge=1, le=99)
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
    order = db.create_order(lines, table_no=body.table,
                            transcript=body.transcript[:2000], language=body.language[:20], source=source)
    await board.broadcast({"type": "order_created", "order": order})
    return order


class StatusBody(BaseModel):
    status: str


@router.patch("/orders/{order_id}")
async def update_order(order_id: int, body: StatusBody):
    if body.status not in db.STATUSES:
        return err(422, "invalid_status", "status must be queued, ready, done, open or billed")
    order = db.set_status(order_id, body.status)
    if not order:
        return err(404, "not_found")
    # A tapped Ready call is the phone calling the customer: the spoken line travels
    # with the update, so every board says the same thing.
    say = ready_announcement(order) if order["status"] == "ready" else ""
    await board.broadcast({"type": "order_updated", "order": order, "say": say})
    return {**order, "say": say}


@router.get("/orders")
def list_orders(status: str | None = None, limit: int = 100):
    if status and status not in db.STATUSES:
        return err(422, "invalid_status")
    return db.list_orders(status, min(max(limit, 1), 500))


# ------------------------------------------------------------------ queue commands

class CommandBody(BaseModel):
    text: str = Field(..., max_length=400)


async def _broadcast_order(order: dict | None, say: str = ""):
    """Push an order to every board. The spoken line travels with it, so the phone
    propped by the tawa says exactly what the server would have said."""
    if order:
        await board.broadcast({"type": "order_updated", "order": order, "say": say})


async def _run_command(text: str) -> dict:
    """Act on a spoken queue command. Plain rules, never the model: a misheard command
    must not cancel the wrong order. The reply always carries what to say aloud."""
    cmd = parse_command(text)
    kind, number = cmd["kind"], cmd.get("number")

    if kind == "none":
        return {"ok": False, "kind": "none", "say": "", "detail": "Not a command."}
    if kind == "ask_number":
        return {"ok": False, "kind": "ask_number", "wanted": cmd["wanted"], "say": "Which number?"}
    if kind == "next":
        waiting = db.list_orders("queued", 1)
        if not waiting:
            return {"ok": False, "kind": "next", "say": "Nothing waiting."}
        order = db.set_status(waiting[0]["id"], "ready")
        say = ready_announcement(order)
        await _broadcast_order(order, say)
        return {"ok": True, "kind": "next", "order": order, "say": say, "text": say, "call": True}

    order = db.get_by_order_no(number)
    if not order:
        return {"ok": False, "kind": kind, "number": number,
                "say": f"Number {spoken_number(number)} is not on the board.",
                "detail": f"no order #{number} today"}

    if kind == "repeat":
        say = ready_announcement(order) if order["status"] == "ready" else order_readback(order)
        return {"ok": True, "kind": "repeat", "order": order, "say": say, "text": say}

    if kind == "cancel":
        if order["status"] == "done":
            return {"ok": False, "kind": "cancel", "order": order,
                    "say": f"Number {spoken_number(number)} is already done.", "detail": "already done"}
        cancelled = db.set_status(order["id"], "done")
        await _broadcast_order(cancelled)
        return {"ok": True, "kind": "cancel", "order": cancelled,
                "say": f"Number {spoken_number(number)} cancelled.", "text": f"Number {spoken_number(number)}, cancelled."}

    if kind == "ready":
        order = db.set_status(order["id"], "ready")
        say = ready_announcement(order)
        await _broadcast_order(order, say)
        return {"ok": True, "kind": "ready", "order": order, "say": say, "text": say, "call": True}

    if kind == "done":
        # Marking an uncalled order done is allowed (he may have handed it over himself),
        # but the reply says so, so a misheard command is caught before it hides an order.
        was_queued = order["status"] == "queued"
        order = db.set_status(order["id"], "done")
        await _broadcast_order(order)
        return {"ok": True, "kind": "done", "order": order,
                "say": f"Number {spoken_number(number)} done.", "text": f"Number {spoken_number(number)}, done.", "was_queued": was_queued}

    return {"ok": False, "kind": kind, "say": "Didn't catch that."}


@router.post("/command")
async def command(body: CommandBody):
    result = await _run_command(body.text)
    result["heard"] = body.text
    return result


class SayBody(BaseModel):
    text: str = Field(..., max_length=2000)
    table: int | None = Field(None, ge=1, le=99)


def _off_menu_say(ticket: dict) -> str:
    words = ", ".join(u["heard_as"] for u in ticket["unmatched"][:3] if u.get("heard_as"))
    return f"{words} not on menu."


@router.post("/say")
async def say(body: SayBody):
    """One utterance from the same mic button: either a queue command or a new order.

    Plain code decides which. A clean order is queued immediately and gets its number
    read back; an order with a word that is not on the menu is handed back for a tap to
    fix, with the offending word spoken aloud.
    """
    result = await _run_command(body.text)
    if result["kind"] != "none":
        result["heard"] = body.text
        if "say" in result:
            result["text"] = result["say"]
        return result

    ticket = await parse_transcript(body.text, body.table)
    if ticket["unmatched"] or not ticket["items"]:
        return {"ok": False, "kind": "order_fix", "ticket": ticket, "heard": body.text,
                "say": _off_menu_say(ticket) if ticket["unmatched"] else "Didn't hear an order, say again."}

    lines = [{"item_id": i["item_id"], "qty": i["qty"], "modifiers": i["modifiers"],
              "heard_as": i.get("heard_as", "")} for i in ticket["items"]]
    # The table is parsed away but not stored: this shop has no tables, an order
    # gets a number. The column stays in the database for older data.
    order = db.create_order(lines, table_no=None, transcript=body.text[:2000],
                            language=ticket["language"][:20], source="voice")
    await board.broadcast({"type": "order_created", "order": order})
    text = order_readback(order)
    return {"ok": True, "kind": "order", "order": order, "ticket": ticket, "heard": body.text,
            "say": text, "text": text}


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
        await ws.send_json({"type": "snapshot", "active": db.list_active(), "done": db.list_orders("done", 10)})
        while True:
            await ws.receive_text()     # keepalive pings from the client
    except WebSocketDisconnect:
        pass
    finally:
        await board.disconnect(ws)
