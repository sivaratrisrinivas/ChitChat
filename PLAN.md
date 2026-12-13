# ChitChat build plan

*Speak the order. Get the chit.* Source of truth: `BUILD_BRIEF.md`. Deadline: Mon 30 Nov 2026, 11:59 pm IST. Aim to submit Monday evening.

> **Round two is done.** The plan below is kept as the record of how it was built.
> The **finale** build changed the user: the owner of a neighbourhood dosa shop takes
> the order and cooks it, so there is no waiter, no table number and no handwritten
> slip. The queue is numbered for the shop's day, the phone calls the customer when
> the dish is ready, and the board is read from across the tawa. What is live now is
> in `README.md`; the folder list and slices below have been updated to match.

## Folder structure

```
chitchat/
├── Dockerfile                 # python:3.11-slim, uvicorn on :8000
├── docker-compose.yml         # service `app`, port 8000, env_file .env (required: false)
├── .env.example               # SARVAM_API_KEY=   (empty)
├── .gitignore                 # .env, *.db, __pycache__, data/chitchat.db
├── .dockerignore
├── requirements.txt           # fastapi, uvicorn[standard], rapidfuzz, httpx, python-multipart
├── README.md                  # section 4.8, written in slice 4
├── PLAN.md
├── app/
│   ├── main.py                # FastAPI app, page routes, static mount, startup (DB init + seed)
│   ├── config.py              # reads SARVAM_API_KEY; key_set() helper
│   ├── db.py                  # sqlite3: schema, insert/list/update orders + items
│   ├── menu.py                # loads data/menu.json, lookup by id, fuzzy match (rapidfuzz), totals
│   ├── parser_rules.py        # rule-based fallback parser (number words EN/HI/KN, "nahi/no/illa" corrections)
│   ├── validate.py            # section 4.4 checks: id exists, fuzzy threshold, qty 1–20, flags
│   ├── board.py               # WebSocket connection manager + broadcast
│   ├── samples.py             # loads data/samples/*, replay
│   ├── routes_api.py          # /api/* endpoints from 4.5
│   └── voice/                 # slice 3
│       ├── stt.py             # Sarvam speech-to-text
│       ├── llm.py             # LLMParser interface + SarvamChatParser (swappable)
│       └── tts.py             # Sarvam Bulbul TTS
├── static/
│   ├── index.html             # landing: two lines, links, "key not set" banner
│   ├── talk.html              # Take order: hold-to-talk, transcript, ticket, tap-to-fix, sample dropdown
│   ├── board.html             # Queue: live cards, oldest first, time since, Ready / Done
│   ├── style.css              # banana-leaf green / filter-coffee brown / receipt off-white, torn-edge cards
│   ├── common.js              # fetch helpers, key status, logo
│   ├── talk.js
│   ├── board.js
│   ├── voice.js               # hold-to-talk recording and upload
│   └── picker.js              # tap-to-fix item picker
├── data/
│   ├── menu.json              # ~40 udupi items, sounds_like in EN/KN/HI, modifiers, sample prices
│   └── samples/
│       └── s01_.../           # transcript.txt, ticket.json, meta.json (label: "scripted"); audio when real clips exist
├── scripts/
│   ├── offscript.py           # sixteen off-script utterances against a running server
│   ├── rehearse.py            # the demo end to end: order, board, ready, the call
│   └── check_ui.py            # the screens in a real browser
└── tests/
    ├── test_parser.py         # fallback parser + validation on the 5 sample transcripts (pytest, run locally)
    ├── test_queue.py          # order numbering, the migration, every command, the number words
    ├── test_modifiers.py      # the notes on each dish, in four languages
    └── test_call.py           # the phone calling the customer
```

## Build order (vertical slices, each runs end to end before the next)

### Slice 1: skeleton that starts with no key
- Dockerfile, docker-compose.yml, requirements.txt, .env.example, .gitignore.
- FastAPI serves `/`, `/talk`, `/board` as static HTML (the old `/waiter` and `/kitchen` still resolve); `GET /api/status` → `{key_set: false}`.
- Landing page shows the "key not set" banner. Logo + palette in style.css.
- **Check:** delete any `.env`, run `docker compose up --build`, curl all three pages and `/api/status`.
- **DoD covered:** "docker compose up --build works with no .env" (first pass), "landing page shows key-not-set banner".

### Slice 2: the full flow with no key (sample mode)
- `data/menu.json` (~40 items). SQLite tables `orders`, `order_items` exactly as 4.3.
- Rule-based parser + section 4.4 code checks; prices/totals in code.
- `POST /api/parse` (fallback path), `POST /api/orders`, `PATCH /api/orders/{id}`, `GET /api/orders?status=open`, `WS /ws/board`, `GET /api/samples`, `POST /api/samples/{id}/replay`, `POST /api/transcribe` → 400 `key_not_set`, `POST /api/readback` → `{fallback: "browser_tts", text}`.
- 5 scripted samples labelled "scripted", including one with "nahi, do" and one Kannada order with modifiers. Seed 2–3 open tickets on first start.
- Take order page: hold-to-talk, sample dropdown, transcript, editable ticket, tap-to-fix for a word that is not on the menu, queue the order. Queue board: live cards, oldest first, time since, Ready (calls the customer) and Done.
- pytest on the 5 sample transcripts vs their `ticket.json`.
- **Check:** no-.env compose run; replay each sample → ticket → readback → board → Done, with two browser tabs.
- **DoD covered:** "sample replay goes through the full flow", "self-correction produces the right quantity" (rule-based path), 300+ lines of our own code.

### Slice 3: live voice (needs a key)
- First: check docs.sarvam.ai for current STT endpoint/model, whether "Sarvam Dictate" with vocabulary exists, the chat completion model name, and the newest Bulbul model. Report findings before writing Sarvam code.
- Hold-to-talk with MediaRecorder → `POST /api/transcribe` → Sarvam STT.
- `POST /api/parse`: **rules first, AI assist** (decided 28 Nov after sarvam-105b scored 4/7 on our test orders vs 7/7 for rules). Rules parse every transcript; if they leave unmatched/unknown words and a key is set, the LLM (`sarvam-105b`, JSON schema, behind an `OrderParser` interface) parses too and the ticket with fewer unmatched lines wins. Same 4.4 checks either way.
- Speech-to-text: Sarvam Dictate (`/v2/dictate`, menu as vocabulary), fallback `saaras:v4` with keyterms. The raw transcript is parsed so self-corrections stay visible. Kannada/Devanagari is transliterated to Latin for matching.
- `POST /api/readback` with key → Sarvam `bulbul:v4-flash` audio; browser speechSynthesis otherwise.
- **Check:** no-.env compose run still works; with your key, a Hinglish and a Kannada order work live.
- **DoD covered:** "live flow works for Hindi + English and for Kannada", "self-correction" (LLM path).

### Slice 4: fix, polish, README
- Tap a red unmatched line → menu picker (search + category) → becomes a matched line. Waiter edits (qty, remove, modifiers) win over model output.
- Readback/confirm polish, empty and error states on the demo screens.
- README exactly per 4.8.
- Fresh-clone test: `git clone` into a temp dir → `docker compose up --build` → follow README word for word.
- **DoD covered:** "unmatched items can be fixed with a tap", "README quickstart works exactly as written", fresh-clone check.

### Not in code (yours, Monday)
Demo video ≤ 3 min, deck PDF (4 sections as text), real sample clips from the field visit, making the repo public. Live link only if everything else is done.

## Rules I'll follow
- `.env` never committed; app starts and shows every screen with no key, tested after every slice.
- Prices, totals, menu validation in code only. No frontend build step.
- After each slice: run, check, commit, 3-line status.
