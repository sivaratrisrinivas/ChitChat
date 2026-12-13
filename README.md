# ChitChat

**Speak the order. Get the chit.**

The owner of a neighbourhood dosa shop takes the order and cooks it, hands full of batter, phone propped near the tawa. He says the order out loud; it joins a numbered queue on his phone, and the phone calls the customer when the dish is ready. No waiter, no tables, no handwritten slip.

> "two idli less chutney, one masala dosa extra oil"
>
> → **Number 14** · Masala Dosa ×1 (extra oil) · Idli ×2 (less chutney)

Built for *India Runs on Voice* (Scaler x Wispr Flow), theme: Livelihoods and small business.

**Demo video (2 min):** <https://youtu.be/iHZZYMTATZc> · **Try it live (sample mode, no install):** <https://chitchat-0jhx.onrender.com>, open Take order, pick a sample order, press Replay; open Queue in a second tab to see it arrive.

<p align="center">
  <img src="docs/take-order.png" width="300" alt="Take order screen: the spoken order as an editable ticket, with the 'nahi, do' correction noted">
  <img src="docs/queue.png" width="560" alt="Queue board: live order cards with the notes under each dish and Ready buttons">
</p>

## Quickstart

You need Docker with Compose v2.24 or newer. No API key is needed.

1. `git clone https://github.com/sivaratrisrinivas/ChitChat.git && cd ChitChat`
2. `docker compose up --build`
3. Open <http://localhost:8000>

Without a key the app runs in **sample mode**. Open the Take order screen, pick a sample order and press **Replay**. To see the order arrive live, open the Queue in a second tab.

## Live voice: add `SARVAM_API_KEY`

Live voice uses [Sarvam AI](https://dashboard.sarvam.ai) for speech-to-text, AI-assisted parsing and speech. One key covers all three.

```bash
cp .env.example .env
# edit .env:  SARVAM_API_KEY=your_key
docker compose up --build
```

The header pill changes from **sample mode** to **live voice**, and the **Hold to talk** button turns on. The browser only allows the microphone on `localhost` or over `https`, so a phone on your Wi-Fi needs an https tunnel to reach the Take order screen. A plain local run (`python -m uvicorn app.main:app`) reads `.env` too, so the key works without Docker.

## Screens

| Screen | For | What it does |
|---|---|---|
| `/` | anyone | Two lines about the product, links to both screens, and a **Key not set** banner when there's no key. |
| `/talk` (Take order) | the cook's phone | One **Hold to talk** button for everything. Say an order ("two idli, one vada") and it joins the queue with the next number, read back aloud. Say a command — "fourteen ready", "next", "fourteen done", "cancel fourteen", "repeat fourteen" — and the phone does it and says the reply. Numbers work as digits, as English words to fifty, and 1–10 in Kannada, Tamil, Telugu and Hindi. Notes are spoken per dish ("one masala dosa less oil"). A word that is not on the menu is spoken back and offered for a tap to fix. The **Replay sample order** dropdown shows without a key, or with `?demo` once a key is set. |
| `/board` (Queue) | the cook's phone, propped up | The order cards over WebSocket, oldest first, the order number the biggest thing on the card so it reads from across the counter. Each card shows the items, the notes under each item, and how long it has waited. **Ready** calls the customer, **Done** clears it, and a ready card turns turmeric and flashes. |

The old paths `/waiter` and `/kitchen` still resolve, so older links and screenshots keep working.

<p align="center">
  <img src="docs/tap-to-fix.png" width="260" alt="A word that is not on the menu, in red, offered for a tap to fix">
  <img src="docs/picker.png" width="260" alt="Tap-to-fix picker: search and menu categories">
</p>

## What we built beyond the APIs

Sarvam gives us speech-to-text, a language model and a voice. Everything that makes ChitChat a working shop counter is our own code, and none of it needs a model at call time.

**The queue is ours.** Order numbers count the shop's day and reset at midnight IST, not the server's midnight. The board sorts oldest first, because the oldest order is the one to cook. Status is `queued → ready → done`, and a card that is ready stays on the board until it is collected, so nothing is cooked and forgotten.

**Commands are parsed in plain code, never by the model.** A misheard command that reached an LLM could cancel a stranger's order or call the wrong customer, so the command grammar is ours: a verb, a number, and a number in any of the four languages. A number past fifty is refused outright rather than shortened — "ninety nine" must not mark order nine ready. A command with no number asks "Which number?" instead of guessing.

**The phone calls the customer.** When an order is called — by a voice command, by "next", or by a tap on the board — the spoken line travels with the update over the websocket and the board says it out loud. The words come from the server, not from a second copy of the wording in JavaScript, so a voice command and a tap say exactly the same thing. Sarvam speaks it; if Sarvam is slow or down, the browser's own voice says it instead. Only the phone that started the call speaks it, so two phones on the same queue do not call the customer twice.

**Number words are ours.** The rule parser knows one, two, three in English to fifty, and one to ten in Kannada, Tamil, Telugu and Hindi, in Latin and in the original script, matched through the same transliterator the menu uses. The same tables drive both the order parser and the command parser. Digits are read as written, because a busy shop gets past fifty orders in a day.

**Customisations are ours.** "One masala dosa less oil, two idli extra chutney, one vada parcel" binds each note to the dish it was said after. The known notes are a rule table — one list of "less"-words and one list of "oil"-words, crossed, so one rule covers four languages instead of four hand-written tables. A note we do not recognise is kept as free text on that item, never dropped: a dropped instruction is a wrong dish.

**The rules parser is ours, and it runs first.** Every transcript goes through it before any model is asked. The model only runs if the rules leave words unplaced, and the ticket with fewer unplaced words wins. Prices, quantities and the final say on every item id are always in code. The parser tries a note before a dish and before a correction marker, so "no chutney" reads as a note even though chutney is on the menu, and a quantity word is never swallowed as a note. A note the rules understood is ours: the model may place a dish we missed and may add a note to a dish that had none, but it may not rewrite what the cook said about a dish — "less chutney" and "no chutney" are opposite dishes. We parse Sarvam's cleaned-up text, not its raw transcript, and we cut a note out of a word the speech-to-text glued it to, so "Masala Dosa EXTRAOil" keeps its "extra oil".

**Every failure gets a spoken line.** "Didn't hear, say again." "Which number?" "Nothing waiting." "Number fourteen is not on the board." "Network slow. Say again." A Sarvam call times out after 8 seconds on a shared venue network and says so; the app never crashes and the queue never loses an order. A global handler turns anything that still slips through into a normal reply with words to say, and an order and its items are written in one transaction, so a refused line rolls the whole order back instead of leaving half an order on the board.

**The board is ours.** WebSocket fan-out, a queue that survives a restart (SQLite, migrated in place with a backup of the old file), and a card layout sized for a phone propped next to a tawa rather than a desk.

**Sample mode is ours.** Five saved orders replay through the same parser and the same queue as live voice, with no key and no network, so the demo works when the venue Wi-Fi does not.

## Architecture

```mermaid
flowchart TB
    subgraph phone["Cook's phone: / (Take order)"]
        direction LR
        talk["Hold to talk<br/>(MediaRecorder)"]
        sample["Replay sample order<br/>(no key needed)"]
        edit["Tap-to-fix red lines"]
        rb["Speak the reply"]
        confirm["Queue it"]
        edit --> rb --> confirm
    end

    subgraph server["FastAPI, one Docker container"]
        say["POST /api/say<br/>command or order?"]
        transcribe["POST /api/transcribe"]
        parse["POST /api/parse"]
        commands["Command grammar<br/>plain code<br/>digits / EN 1-50 / KN TA TE HI 1-10"]
        rules["Rule parser<br/>number words, corrections<br/>notes per dish, fuzzy menu match"]
        checks["Code checks, no LLM<br/>item must be in menu.json<br/>qty 1-20, prices from menu"]
        speak["POST /api/speak"]
        orders["POST /api/orders<br/>PATCH /api/orders/{id}"]
        db[("SQLite<br/>orders, order_items<br/>order_no per shop day")]
        ws["WS /ws/board"]
    end

    subgraph sarvam["Sarvam AI, only with SARVAM_API_KEY"]
        stt["Dictate with menu vocabulary<br/>fallback: Saaras v4"]
        llm["sarvam-105b<br/>JSON-schema parse"]
        tts["Bulbul v4 TTS"]
    end

    subgraph board["Queue board: /board"]
        cards["Live order cards<br/>Ready / Done"]
    end

    talk -- audio --> transcribe
    transcribe -.-> stt
    transcribe -- transcript --> say
    sample -- saved transcript --> say
    say --> commands
    say --> parse
    parse --> rules --> checks
    parse -. words left over .-> llm -.-> checks
    checks -- ticket --> edit
    rb --> speak -.-> tts
    confirm --> orders
    orders --> db
    orders --> ws -- live push --> cards
    cards -- Ready / Done --> orders

    classDef ai fill:#fff4d6,stroke:#e0a526,stroke-dasharray:4 3,color:#5a3a22
    classDef code fill:#e3eedb,stroke:#2f6b2f,color:#1f4a1f
    classDef ui fill:#fbf8f1,stroke:#5a3a22,color:#2a1d14
    class stt,llm,tts ai
    class say,transcribe,parse,commands,rules,checks,speak,orders,db,ws code
    class talk,sample,edit,rb,confirm,cards ui
```

Solid arrows run with no key. Dashed arrows and yellow boxes are the Sarvam paths, used only when a key is set. If a Sarvam call fails, the app falls back to the rules ticket or to the browser's voice.

- **Backend:** Python 3.11, FastAPI, Uvicorn, SQLite (standard library), `rapidfuzz` for menu matching, `httpx` for Sarvam calls.
- **Frontend:** plain HTML, vanilla JS and one CSS file, served by FastAPI. No build step.
- **Data:** `data/menu.json` (43 items with `sounds_like` spellings in Latin, Kannada, Tamil, Telugu and Devanagari scripts), and SQLite tables `orders` and `order_items`.
- **Swappable AI:** the LLM sits behind an `OrderParser` interface (`app/voice/llm.py`), and speech-to-text is one module (`app/voice/stt.py`). The rule parser, the command grammar and the menu checks need no AI at all.

API: `POST /api/transcribe`, `POST /api/say`, `POST /api/command`, `POST /api/speak`, `POST /api/parse`, `POST /api/orders`, `PATCH /api/orders/{id}`, `GET /api/orders?status=queued`, `WS /ws/board`, `GET /api/samples`, `POST /api/samples/{id}/replay`, `GET /api/menu`, `GET /api/status`.

## What's real and what's sample data

| Real | Sample |
|---|---|
| Rule parser, fuzzy menu matching, self-corrections, per-dish notes, quantity checks | The menu and **all prices**: a typical Bengaluru udupi menu with made-up prices, not from a real restaurant |
| The command grammar, the number words, the shop-day order numbers, the queue | The 5 sample orders are **scripted** transcripts with no audio, labelled "scripted" in the app. They are placeholders until real recorded orders from a restaurant visit replace them. |
| Live speech-to-text, LLM parsing and Bulbul speech (with a key) | The 2 tickets already on the board at first start are seeded from the samples |
| WebSocket board, SQLite storage, Ready and Done, migration of an older database | |
| Tap-to-fix picker and the cook's edits (these always win over the parser) | |

## Limits

- One shop, no logins, no payments, no printer, no POS link. These are out of scope for this round.
- Five languages are supported and tested: Kannada, Tamil, Telugu, Hindi and English, mixed in any script. Sarvam understands more Indian languages, but the rule parser doesn't know their number words and correction words yet.
- Live voice was tested with generated speech (Sarvam Bulbul voices), not yet with real customers. In one Telugu clip, speech-to-text heard కాదు ("no") as "color", so the correction was missed; the readback catches that, and one tap fixes it.
- The spoken reply is always in English, the language the queue card is in.
- Each voice clip is capped at 28 seconds (Sarvam's limit for one request is 30 s).
- Live voice needs the microphone, so it only works on `localhost` or over `https`.
- Without a key, the reply uses the browser's built-in voice, which varies by browser and OS.
- Orders persist in a Docker volume (`chitchat-data`). Run `docker compose down -v` to start with an empty queue.

## How sample mode works

Judges have no key, so the full flow runs without one:

1. **Replay sample order** on `/` loads a saved order from `data/samples/<id>/`: `transcript.txt`, the expected `ticket.json`, and `meta.json` (title, table, label). If an `audio.webm` or `audio.wav` file is present, it plays in the browser.
2. The transcript goes through the same `POST /api/say` as live voice, and the same rule parser. Nothing is pre-baked.
3. From there it's the normal flow: the order is queued with the next number and read aloud, a red line can be fixed with a tap, and the card appears on `/board`, where **Ready** calls the customer and **Done** clears it.

The five samples cover a Hinglish self-correction ("nahi, do"), a Kannada-script order with notes ("no onion", "parcel"), romanised Kannada with the quantity after the item, an item swapped mid-sentence, and two items that aren't on the menu, to show tap-to-fix. To add a real recorded order, create a new folder in `data/samples/` with the same three files plus `audio.webm`.

Tests: `pip install -r requirements.txt pytest && pytest` checks the rule parser against every sample's expected ticket, plus Tamil and Telugu orders (real speech-to-text output and romanised forms), the order numbering, the migration of an older database, every queue command, the notes on each dish, and the number words in all four languages.

There is also an off-script suite that runs against a **running server** and checks the things a cook says that are in no test set — a note on one dish only, two notes on two dishes, an unknown note kept, a dish not on the menu, silence, a number past fifty, a command with no number, and cancelling an order that is already gone. It needs no key, so the mentors can run it as well:

```bash
python scripts/offscript.py http://127.0.0.1:8000
```

Three more checks run against a running server:

```bash
# every phrase we show in the README and the deck actually works
python scripts/check_docs.py http://127.0.0.1:8000

# the whole voice path without a microphone: Sarvam speaks an order, that audio
# goes back into Sarvam's speech-to-text, and the transcript goes on the queue
python scripts/check_voice.py http://127.0.0.1:8000

# the screens in a real browser: no console errors, the cards render, the number
# is the biggest thing on the card, the notes are on it, nothing overflows
python scripts/check_ui.py http://127.0.0.1:8000
```

And one that walks the whole demo, the way it will be performed — say an order, see it on the board over the websocket, say "ready", hear the phone call the customer in the real Sarvam voice, say "done":

```bash
python scripts/rehearse.py http://127.0.0.1:8000
```
