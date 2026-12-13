"""The whole voice path, minus the microphone.

Sarvam speaks an order, that audio goes back into Sarvam's speech-to-text, and
the transcript goes through the parser and onto the queue. If this works, the
mic path works: the only thing left is the microphone itself.
"""
import json
import sys
import urllib.error
import urllib.request

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"

ORDER = "two idli less chutney, one masala dosa extra oil"


def post_json(path, payload):
    req = urllib.request.Request(B + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def post_multipart(path, filename, data, content_type):
    boundary = "----chitchatfinale"
    body = b""
    body += f"--{boundary}\r\n".encode()
    body += (f'Content-Disposition: form-data; name="audio"; filename="{filename}"\r\n').encode()
    body += f"Content-Type: {content_type}\r\n\r\n".encode()
    body += data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(B + path, data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, {"detail": e.read().decode()[:200]}


print(f"1. Sarvam speaks the order: {ORDER!r}")
audio = post_json("/api/speak", {"text": ORDER})
if not audio.startswith(b"RIFF"):
    print("   FAIL: no audio came back:", audio[:200])
    sys.exit(1)
print(f"   {len(audio)} bytes of real wav")

print("\n2. that audio goes into Sarvam's speech-to-text")
status, r = post_multipart("/api/transcribe", "order.wav", audio, "audio/wav")
print(f"   status {status}: {r}")
if status != 200 or "transcript" not in r:
    print("   FAIL: nothing came back")
    sys.exit(1)
heard = r["transcript"]
print(f"   heard: {heard!r}")

print("\n3. the transcript goes on the queue")
req = urllib.request.Request(B + "/api/say", data=json.dumps({"text": heard}).encode(),
                             headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=60) as resp:
    d = json.loads(resp.read().decode())
print(f"   the phone says: {d.get('say')}")
for i in d.get("order", {}).get("items", []):
    print(f"      {i['qty']} x {i['name']} {i['modifiers']}")

print("\nTHE VOICE PATH WORKS")
