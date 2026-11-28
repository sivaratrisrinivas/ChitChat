# ChitChat

**Speak the order. Get the chit.**

A waiter at a neighbourhood restaurant speaks a table's order in whatever mix of Kannada, Tamil, Telugu, Hindi and English comes naturally. The kitchen gets a clean, itemised ticket on a live board. This replaces the handwritten order slip and the English-only POS menu.

> "Table 4, do masala dosa, ek filter coffee, nahi, do filter coffee, ek vada no chutney."
>
> → **Table 4** · Masala Dosa ×2 · Filter Coffee ×2 · Medu Vada ×1 (no chutney)

Built for *India Runs on Voice* (Scaler x Wispr Flow), theme: Livelihoods and small business.

**Demo video (2 min):** <https://youtu.be/iHZZYMTATZc> · **Try it live (sample mode, no install):** <https://chitchat-0jhx.onrender.com>, open Waiter, pick a sample order, press Replay; open Kitchen in a second tab to see it arrive.

<p align="center">
  <img src="docs/waiter-ticket.png" width="260" alt="Waiter screen: the spoken order as an editable ticket, with the 'nahi, do' correction noted">
  <img src="docs/kitchen.png" width="560" alt="Kitchen board: live ticket cards with Done buttons">
</p>

## Quickstart

You need Docker with Compose v2.24 or newer. No API key is needed.

1. `git clone https://github.com/sivaratrisrinivas/ChitChat.git && cd ChitChat`
2. `docker compose up --build`
3. Open <http://localhost:8000>

Without a key the app runs in **sample mode**. Open the Waiter screen, pick a sample order and press **Replay**. To see the order arrive live, open the Kitchen board in a second tab.

## Live voice: add `SARVAM_API_KEY`

Live voice uses [Sarvam AI](https://dashboard.sarvam.ai) for speech-to-text, AI-assisted parsing and readback. One key covers all three.

```bash
cp .env.example .env
# edit .env:  SARVAM_API_KEY=your_key_here
docker compose up --build
```

The header pill changes from **sample mode** to **live voice**, and the **Hold to talk** button turns on. The browser only allows the microphone on `localhost` or over `https`, so a phone on your Wi-Fi needs an https tunnel to reach the waiter screen.

## Screens

| Screen | For | What it does |
|---|---|---|
| `/` | anyone | Two lines about the product, links to both screens, and a **Key not set** banner when there's no key. |
| `/waiter` | phone | **Hold to talk** and say the table first ("Table 4, do masala dosa…"). The table comes from the words; the 1–12 picker opens on the chit only if no table was heard, or when you tap the table to change it. Change quantities, notes ("no onion", "parcel") or lines. Red lines are words that aren't on the menu: tap the suggested item to fix it in one tap, or tap the line to pick from the menu. A clean chit **reads itself back** (the speaker button replays it), then **Confirm & send**. The **Replay sample order** dropdown shows without a key, or with `?demo` once a key is set. |
| `/kitchen` | laptop or tablet | Live ticket cards over WebSocket, newest first, with table, time, items, quantities, notes and time since the order. A card turns amber after 10 minutes and red after 20, and a soft chime plays for each new ticket. **Done** clears a card, and **Undo** under **Recently done** brings it back. |

<p align="center">
  <img src="docs/waiter-unmatched.png" width="260" alt="Two red lines for words that aren't on the menu">
  <img src="docs/picker.png" width="260" alt="Tap-to-fix picker: search and menu categories">
</p>

## Architecture

```mermaid
flowchart TB
    subgraph phone["Waiter phone: /waiter"]
        direction LR
        talk["Hold to talk<br/>(MediaRecorder)"]
        sample["Replay sample order<br/>(no key needed)"]
        edit["Editable ticket<br/>tap-to-fix red lines"]
        rb["Read back"]
        confirm["Confirm & send"]
        edit --> rb --> confirm
    end

    subgraph server["FastAPI, one Docker container"]
        transcribe["POST /api/transcribe"]
        parse["POST /api/parse"]
        rules["Rule parser<br/>number words EN / HI / KN / TA / TE<br/>'nahi', 'illa', 'kaadu' corrections<br/>fuzzy menu match, word by word"]
        checks["Code checks, no LLM<br/>item must be in menu.json<br/>qty 1–20, prices from menu"]
        readback["POST /api/readback<br/>no key: text for browser speech"]
        orders["POST /api/orders<br/>PATCH /api/orders/{id}"]
        db[("SQLite<br/>orders, order_items")]
        ws["WS /ws/board"]
    end

    subgraph sarvam["Sarvam AI, only with SARVAM_API_KEY"]
        stt["Dictate with menu vocabulary<br/>fallback: Saaras v4"]
        llm["sarvam-105b<br/>JSON-schema parse"]
        tts["Bulbul v4 TTS"]
    end

    subgraph kitchen["Kitchen board: /kitchen"]
        cards["Live ticket cards<br/>Done / Undo"]
    end

    talk -- audio --> transcribe
    transcribe -.-> stt
    transcribe -- transcript --> parse
    sample -- saved transcript --> parse
    parse --> rules --> checks
    parse -. words left over .-> llm -.-> checks
    checks -- ticket --> edit
    rb --> readback -.-> tts
    confirm --> orders
    orders --> db
    orders --> ws -- live push --> cards
    cards -- Done --> orders

    classDef ai fill:#fff4d6,stroke:#e0a526,stroke-dasharray:4 3,color:#5a3a22
    classDef code fill:#e3eedb,stroke:#2f6b2f,color:#1f4a1f
    classDef ui fill:#fbf8f1,stroke:#5a3a22,color:#2a1d14
    class stt,llm,tts ai
    class transcribe,parse,rules,checks,readback,orders,db,ws code
    class talk,sample,edit,rb,confirm,cards ui
```

Solid arrows run with no key. Dashed arrows and yellow boxes are the Sarvam paths, used only when a key is set. If a Sarvam call fails, the app falls back to the rules ticket or to the browser's voice.

- **Backend:** Python 3.11, FastAPI, Uvicorn, SQLite (standard library), `rapidfuzz` for menu matching, `httpx` for Sarvam calls.
- **Frontend:** plain HTML, vanilla JS and one CSS file, served by FastAPI. No build step.
- **Data:** `data/menu.json` (41 udupi items with `sounds_like` spellings in Latin, Kannada, Tamil, Telugu and Devanagari scripts), and SQLite tables `orders` and `order_items`.
- **Swappable AI:** the LLM sits behind an `OrderParser` interface (`app/voice/llm.py`), and speech-to-text is one module (`app/voice/stt.py`). The rule parser and the menu checks need no AI at all.

API: `POST /api/transcribe`, `POST /api/parse`, `POST /api/readback`, `POST /api/orders`, `PATCH /api/orders/{id}`, `GET /api/orders?status=open`, `WS /ws/board`, `GET /api/samples`, `POST /api/samples/{id}/replay`, `GET /api/menu`, `GET /api/status`.

## What's real and what's sample data

| Real | Sample |
|---|---|
| Rule parser, fuzzy menu matching, self-corrections, quantity checks | The menu and **all prices**: a typical Bengaluru udupi menu with made-up prices, not from a real restaurant |
| Live speech-to-text, LLM parsing and Bulbul readback (with a key) | The 5 sample orders are **scripted** transcripts with no audio, labelled "scripted" in the app. They are placeholders until real recorded orders from a restaurant visit replace them. |
| WebSocket board, SQLite storage, Done and Undo | The 3 tickets already on the board at first start are seeded from the samples |
| Tap-to-fix picker and waiter edits (these always win over the parser) | |

## Limits

- One restaurant, no logins, no payments, no printer, no POS link. These are out of scope for this round.
- Five languages are supported and tested: Kannada, Tamil, Telugu, Hindi and English, mixed in any script. Sarvam understands more Indian languages, but the rule parser doesn't know their number words and correction words yet.
- Live voice was tested with generated speech (Sarvam Bulbul voices, 2–3 orders per language through `/waiter`), not yet with real waiters. In one Telugu clip, speech-to-text heard కాదు ("no") as "color", so the correction was missed; the readback catches that, and one tap fixes it.
- Readback is always in English, the language the kitchen ticket is in.
- Each voice clip is capped at 28 seconds (Sarvam's limit for one request is 30 s).
- Live voice needs the microphone, so it only works on `localhost` or over `https`.
- Without a key, readback uses the browser's built-in voice, which varies by browser and OS.
- Orders persist in a Docker volume (`chitchat-data`). Run `docker compose down -v` to start with an empty board.

## How sample mode works

Judges have no key, so the full flow runs without one:

1. **Replay sample order** on `/waiter` loads a saved order from `data/samples/<id>/`: `transcript.txt`, the expected `ticket.json`, and `meta.json` (title, table, label). If an `audio.webm` or `audio.wav` file is present, it plays in the browser.
2. The transcript goes through the same `POST /api/parse` as live voice. Without a key, that is the **rule-based parser** alone, so sample mode really parses each order. Nothing is pre-baked.
3. From there it's the normal flow: edit or tap-to-fix, the automatic **readback** (browser speech), **Confirm & send**, the card appears on `/kitchen`, then tap the card (or its **Done** button).

The five samples cover a Hinglish self-correction ("nahi, do"), a Kannada-script order with notes ("no onion", "parcel"), romanised Kannada with the quantity after the item, an item swapped mid-sentence, and two items that aren't on the menu, to show tap-to-fix. To add a real recorded order, create a new folder in `data/samples/` with the same three files plus `audio.webm`.

Tests: `pip install -r requirements.txt pytest && pytest` checks the rule parser against every sample's expected ticket, plus Tamil and Telugu orders (real speech-to-text output and romanised forms).
