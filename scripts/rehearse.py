"""Rehearse the demo, exactly as it will be performed.

    I say a customer's order  ->  it is on the board  ->  "fourteen ready"
    ->  the phone calls the customer.

Nothing is mocked: this is the running app, the real websocket, the real
Sarvam TTS. It only checks that the demo lands.

    python scripts/rehearse.py [base-url]

The default is http://127.0.0.1:8000.
"""
import asyncio
import json
import sys
import urllib.request

import websockets

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
WS = "ws://" + B.split("://", 1)[1] + "/ws/board"


def post(path, payload, timeout=45):
    req = urllib.request.Request(B + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def get(path, timeout=20):
    with urllib.request.urlopen(B + path, timeout=timeout) as r:
        return json.loads(r.read().decode())


async def main():
    async with websockets.connect(WS) as ws:
        await asyncio.wait_for(ws.recv(), timeout=10)        # the snapshot

        print("=== 1. I say a customer's order ===")
        said = "one masala dosa less oil, two idli extra chutney, one vada parcel"
        result = post("/api/say", {"text": said})
        order = result["order"]
        number = order["order_no"]
        print(f"   said: {said}")
        print(f"   the phone says: {result['say']}")

        print("\n=== 2. #14 is on the board ===")
        board = get("/api/orders")
        on_board = next((o for o in board if o["order_no"] == number), None)
        if not on_board:
            print("   NOT ON THE BOARD - the demo stops here")
            return 1
        print(f"   #{on_board['order_no']} {on_board['status']}")
        for line in on_board["items"]:
            notes = f"  [{', '.join(line['modifiers'])}]" if line["modifiers"] else ""
            print(f"      {line['qty']}x {line['name']}{notes}")

        print("\n=== 3. the board hears it over the websocket ===")
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        print(f"   {msg['type']}  #{msg['order']['order_no']}  {msg['order']['status']}")

        print("\n=== 4. I say \"fourteen ready\" ===")
        words = "fourteen" if number == 14 else str(number)
        ready = post("/api/command", {"text": f"{words} ready"})
        print(f"   the phone calls the customer: {ready['say']}")

        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        print(f"   the board got: {msg['type']}  #{msg['order']['order_no']}  {msg['order']['status']}")
        print(f"   and the words to speak: {msg.get('say')}")

        print("\n=== 5. the customer is called, in the real voice ===")
        req = urllib.request.Request(B + "/api/speak", data=json.dumps({"text": ready["say"]}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=45) as r:
            kind = r.headers.get("Content-Type")
            body = r.read()
        if "audio" in (kind or ""):
            print(f"   Sarvam returned {len(body)} bytes of {kind}")
            print(f"   it is a real WAV: {body[:4] == b'RIFF'}")
        else:
            print(f"   Sarvam was not reachable; the browser voice would say it: {body[:120]}")

        print("\n=== 6. I say \"fourteen done\" ===")
        done = post("/api/command", {"text": f"{words} done"})
        print(f"   {done['say']}")
        board = get("/api/orders")
        still = next((o for o in board if o["order_no"] == number), None)
        print(f"   #{number} is now {still['status'] if still else 'gone from the board'}")

    print("\nTHE DEMO LANDS")
    return 0


raise SystemExit(asyncio.run(main()))
