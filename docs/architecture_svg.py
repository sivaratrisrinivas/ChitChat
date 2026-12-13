"""Draw the ChitChat architecture from the Celesketch model, as an SVG.

The model is the source of truth:
https://www.celesketch.com/p/k8bhc3vjrgb9tdejdd5adb42925804ca
Its public API returns the components and the connections; this script lays
them out as a flat diagram a judge can read in one screen.

Run it after changing the model:
    python docs/architecture_svg.py
"""
import json
import urllib.request
from pathlib import Path

PROJECT = "k8bhc3vjrgb9tdejdd5adb42925804ca"
HERE = Path(__file__).resolve().parent

# The app's own palette, so the diagram looks like the product.
TEAL = "#0b6670"
LEAF_SOFT = "#dcefee"
LEAF_LINE = "#b9dedb"
INK = "#1d1a17"
COFFEE_SOFT = "#6f6a62"
PAPER = "#fffcf3"
CHILI = "#c8162f"
GOLD = "#d99a12"
GOLD_SOFT = "#fff8e3"
RULE = "#cfded9"
BOX = "#f6f9f7"


def fetch() -> dict:
    url = f"https://www.celesketch.com/api/public/{PROJECT}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode())


def build(doc: dict) -> str:
    by_slug = {c.get("slug") or c["id"]: c for c in doc["components"]}

    def name(slug: str) -> str:
        return by_slug[slug]["name"]

    W, H = 1340, 700
    o = []
    add = o.append

    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="Inter, Segoe UI, system-ui, -apple-system, sans-serif">')
    add(f'<rect width="{W}" height="{H}" fill="{PAPER}"/>')
    add('<defs>')
    add(f'<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{COFFEE_SOFT}"/></marker>')
    add(f'<marker id="ta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{TEAL}"/></marker>')
    add(f'<marker id="ga" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{GOLD}"/></marker>')
    add('</defs>')

    # ------------------------------------------------------------ headings
    def heading(x, text, width=250):
        add(f'<text x="{x}" y="52" font-size="12.5" font-weight="700" fill="{TEAL}" '
            f'letter-spacing="0.09em">{text.upper()}</text>')
        add(f'<line x1="{x}" y1="60" x2="{x + width}" y2="60" stroke="{RULE}" stroke-width="2"/>')

    heading(40, "The phone")
    heading(340, "One Docker container", 380)
    heading(840, "Sarvam AI, only with a key", 250)
    heading(1120, "Shipped as", 190)

    # ------------------------------------------------------------ helpers
    def box(x, y, w, h, title, fill=BOX, stroke=RULE, fs=12.5, sub=None, sub_fill=COFFEE_SOFT,
            title_fill=INK, weight="600", rx=7):
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="1.3"/>')
        if sub:
            add(f'<text x="{x + 11}" y="{y + 18}" font-size="{fs}" font-weight="{weight}" '
                f'fill="{title_fill}">{title}</text>')
            add(f'<text x="{x + 11}" y="{y + 33}" font-size="10.5" fill="{sub_fill}">{sub}</text>')
        else:
            add(f'<text x="{x + w/2}" y="{y + h/2 + 4.5}" font-size="{fs}" font-weight="{weight}" '
                f'fill="{title_fill}" text-anchor="middle">{title}</text>')

    def arrow(x1, y1, x2, y2, text=None, color=COFFEE_SOFT, dashed=False, marker="a",
              tx=None, ty=None, bend=0):
        d = f' stroke-dasharray="5 4"' if dashed else ""
        if bend:
            cx = (x1 + x2) / 2
            path = f'M {x1} {y1} C {cx} {y1 + bend}, {cx} {y2 + bend}, {x2} {y2}'
        else:
            path = f'M {x1} {y1} L {x2} {y2}'
        add(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="1.5"{d} '
            f'marker-end="url(#{marker})"/>')
        if text:
            mx = tx if tx is not None else (x1 + x2) / 2
            my = ty if ty is not None else (y1 + y2) / 2 - 6
            add(f'<text x="{mx}" y="{my}" font-size="10.5" fill="{color}" '
                f'text-anchor="middle">{text}</text>')

    # ------------------------------------------------------------ the phone
    box(40, 78, 250, 66, "Take order", fill=LEAF_SOFT, stroke=LEAF_LINE, fs=13.5,
        sub="talk.js · voice.js · picker.js · common.js")
    box(40, 176, 250, 66, "Queue board", fill=LEAF_SOFT, stroke=LEAF_LINE, fs=13.5,
        sub="board.js · card render · WebSocket client")
    add(f'<text x="165" y="264" font-size="10.5" fill="{COFFEE_SOFT}" text-anchor="middle">'
        f'one phone, propped by the tawa</text>')

    # ------------------------------------------------------------ the server
    SX, SY, SW = 340, 78, 430
    add(f'<rect x="{SX}" y="{SY}" width="{SW}" height="398" rx="12" fill="#ffffff" '
        f'stroke="{TEAL}" stroke-width="2"/>')
    add(f'<text x="{SX + SW/2}" y="{SY + 26}" font-size="14" font-weight="700" fill="{TEAL}" '
        f'text-anchor="middle">{name("fastapi-app")}</text>')
    add(f'<text x="{SX + SW/2}" y="{SY + 43}" font-size="10.5" fill="{COFFEE_SOFT}" '
        f'text-anchor="middle">FastAPI · SQLite · menu.json (43 items, 5 scripts) · one file</text>')

    # The flow inside the server, in the order it happens.
    ix, iw = SX + 16, SW - 32 - 150
    steps = [
        ("api-routes", "API routes", "one endpoint, plain code decides", "ours"),
        ("command-grammar", "Command grammar", "command parse · spoken lines", "ours"),
        ("rule-parser", "Rule parser", "the menu match, the number words, the notes", "ours"),
        ("parsing", "Parsing", "the model runs only if a word is left over", "ours"),
        ("code-checks", "Code checks", "on the menu, the qty, the price", "ours"),
        ("sqlite-db", "SQLite (orders)", "one number per order, per shop day", "ours"),
        ("board-fanout", "Board fan-out", "WebSocket to every board", "ours"),
        ("speech-to-text", "Speech to text · text to speech", "Sarvam, or the browser's voice", "ours"),
    ]
    iy = SY + 66
    box_top = {}
    for i, (slug, title, sub, kind) in enumerate(steps, 1):
        h = 34
        fill = "#ffffff" if kind == "ours" else BOX
        add(f'<rect x="{ix}" y="{iy}" width="{iw}" height="{h}" rx="7" fill="{fill}" '
            f'stroke="{RULE}" stroke-width="1.2"/>')
        add(f'<circle cx="{ix + 16}" cy="{iy + h/2}" r="9" fill="{TEAL}"/>')
        add(f'<text x="{ix + 16}" y="{iy + h/2 + 4}" font-size="10.5" font-weight="700" '
            f'fill="#ffffff" text-anchor="middle">{i}</text>')
        add(f'<text x="{ix + 32}" y="{iy + 15}" font-size="12.5" font-weight="600" '
            f'fill="{INK}">{title}</text>')
        add(f'<text x="{ix + 32}" y="{iy + 28}" font-size="10" fill="{COFFEE_SOFT}">{sub}</text>')
        box_top[slug] = (ix, iy, iw, h)
        iy += h + 5

    # menu.json is data the steps read, not a step itself: it sits in its own
    # column inside the server frame.


    # ------------------------------------------------------------ Sarvam
    AX, AY, AW, AH = 840, 78, 250, 208
    add(f'<rect x="{AX}" y="{AY}" width="{AW}" height="{AH}" rx="12" fill="{GOLD_SOFT}" '
        f'stroke="{GOLD}" stroke-width="2" stroke-dasharray="6 4"/>')
    add(f'<text x="{AX + AW/2}" y="{AY + 26}" font-size="14" font-weight="700" fill="{GOLD}" '
        f'text-anchor="middle">{name("sarvam-ai")}</text>')
    ay = AY + 42
    for slug in ("sarvam-dictate", "sarvam-chat", "sarvam-bulbul", "sarvam-saaras"):
        add(f'<rect x="{AX + 14}" y="{ay}" width="{AW - 28}" height="32" rx="7" fill="#ffffff" '
            f'stroke="{GOLD}" stroke-width="1.2"/>')
        add(f'<text x="{AX + AW/2}" y="{ay + 20}" font-size="12" font-weight="600" '
            f'fill="{INK}" text-anchor="middle">{name(slug)}</text>')
        ay += 37

    # ------------------------------------------------------------ Docker
    box(1120, 78, 170, 66, "Docker image", fill="#ffffff", stroke=COFFEE_SOFT, fs=13)

    # ------------------------------------------------------------ the flow
    def left_edge(slug):
        x, y, w, h = box_top[slug]
        return x, y + h / 2

    # Take order -> API routes
    arrow(290, 104, left_edge("api-routes")[0], left_edge("api-routes")[1],
          "POST /api/say", color=TEAL, marker="ta", tx=315, ty=98)

    # the numbered steps inside the server, down the column
    order = ["api-routes", "command-grammar", "rule-parser", "parsing",
             "code-checks", "sqlite-db", "board-fanout"]
    for a, b in zip(order, order[1:]):
        ax, ay, aw, ah = box_top[a]
        bx, by, bw, bh = box_top[b]
        add(f'<path d="M {ax + 16} {ay + ah} L {ax + 16} {by}" fill="none" stroke="{TEAL}" '
            f'stroke-width="1.4" marker-end="url(#ta)"/>')

    # server -> Sarvam: three dashed hops, each leaving the right of the frame
    for slug, off, target_y, text in (
        ("speech-to-text", 8, AY + 58, "speech to text"),
        ("parsing", 22, AY + 95, "only if the rules miss"),
        ("speech-to-text", 26, AY + 132, "text"),
    ):
        x, y, w, h = box_top[slug]
        sx = x + w
        sy = y + off
        mid = sx + 24
        add(f'<path d="M {sx} {sy} L {mid} {sy} L {mid} {target_y} L {AX - 3} {target_y}" '
            f'fill="none" stroke="{GOLD}" stroke-width="1.4" stroke-dasharray="5 4" '
            f'marker-end="url(#ga)"/>')
        add(f'<text x="{mid + 8}" y="{target_y - 6}" font-size="10.5" fill="{GOLD}">{text}</text>')

    # Board fan-out -> the Queue board
    bx, by, bw, bh = box_top["board-fanout"]
    add(f'<path d="M {bx} {by + 12} L {bx - 34} {by + 12} L {bx - 34} 205 L {290} 205" '
        f'fill="none" stroke="{TEAL}" stroke-width="1.5" marker-end="url(#ta)"/>')
    add(f'<text x="{(bx - 34 + 290)/2}" y="198" font-size="10.5" fill="{TEAL}" '
        f'text-anchor="middle">order events</text>')

    # the Queue board -> the server, a tap sends the same words back
    add(f'<path d="M 290 234 L {SX - 4} 234" fill="none" stroke="{TEAL}" stroke-width="1.5" '
        f'marker-end="url(#ta)"/>')
    add(f'<text x="{(290 + SX)/2}" y="228" font-size="10.5" fill="{TEAL}" '
        f'text-anchor="middle">speak the order</text>')

    # Docker image -> the server, routed under the Sarvam box so nothing overlaps
    dock_y = AY + AH + 26
    add(f'<path d="M 1205 {78 + 66} L 1205 {dock_y} L {SX + SW + 6} {dock_y} '
        f'L {SX + SW + 6} {SY + 20} L {SX + SW} {SY + 20}" fill="none" '
        f'stroke="{COFFEE_SOFT}" stroke-width="1.5" marker-end="url(#a)"/>')
    add(f'<text x="{(1205 + SX + SW + 6)/2}" y="{dock_y - 7}" font-size="10.5" '
        f'fill="{COFFEE_SOFT}" text-anchor="middle">runs</text>')

    # ------------------------------------------------------------ the story
    add(f'<line x1="40" y1="486" x2="{W - 40}" y2="486" stroke="{RULE}" stroke-width="1"/>')
    add(f'<text x="40" y="516" font-size="13.5" font-weight="700" fill="{TEAL}">'
        f'The order, end to end</text>')
    steps_txt = [
        "The cook holds the phone and says the order. Nothing is tapped.",
        "Plain code decides whether it was a command or an order, before any model is asked.",
        "The rule parser reads it: the menu match, the number words, the notes on each dish.",
        "Only if a word is left over does the model get asked, and only for that word.",
        "Code checks the ticket: the dish is on the menu, the quantity is sane, the price is the menu's.",
        "The order is given the next number of the shop day and lands on the Queue, oldest first.",
        "The cook says “fourteen ready”; the phone announces it. The number is all anyone needs.",
    ]
    sy = 540
    for i, text in enumerate(steps_txt, 1):
        add(f'<circle cx="50" cy="{sy - 4}" r="9.5" fill="{TEAL}"/>')
        add(f'<text x="50" y="{sy}" font-size="10.5" font-weight="700" fill="#ffffff" '
            f'text-anchor="middle">{i}</text>')
        add(f'<text x="70" y="{sy}" font-size="12" fill="{INK}">{text}</text>')
        sy += 22

    # legend
    add(f'<line x1="840" y1="512" x2="890" y2="512" stroke="{GOLD}" stroke-width="2" '
        f'stroke-dasharray="6 4"/>')
    add(f'<text x="898" y="516" font-size="11.5" fill="{COFFEE_SOFT}">'
        f'Sarvam AI, only when a key is set</text>')
    add(f'<line x1="840" y1="536" x2="890" y2="536" stroke="{TEAL}" stroke-width="1.5"/>')
    add(f'<text x="898" y="540" font-size="11.5" fill="{COFFEE_SOFT}">'
        f'our own code, no model involved</text>')
    add(f'<text x="40" y="{H - 16}" font-size="10.5" fill="{COFFEE_SOFT}">'
        f'Drawn from the Celesketch model of this codebase: celesketch.com/p/{PROJECT}</text>')

    add("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    doc = fetch()["document"]
    svg = build(doc)
    (HERE / "architecture.svg").write_text(svg, encoding="utf-8")
    print(f"wrote {HERE / 'architecture.svg'} ({len(svg)} bytes)")
