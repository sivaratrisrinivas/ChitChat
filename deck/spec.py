"""The deck, as one spec.

Every slide is a list of elements with their position in inches. Both renderers
use these numbers, so the PowerPoint and the PDF are the same deck.
"""
from pathlib import Path

HERE = Path(__file__).parent
IMG = HERE / "images"

# The app's palette, so the deck and the app look like the same product.
TEAL = "#0b6670"
DEEP = "#063a42"
INK = "#3b2a20"
PAPER = "#fffdf8"
CREAM = "#f4f0e6"
CHILI = "#c8162f"
LEAF = "#1e7a46"
WHITE = "#ffffff"
GOLD = "#e0a422"
MUTED = "#9a9286"

FONT = "DejaVu Sans"
SLIDE_W, SLIDE_H = 13.333, 7.5


def T(x, y, w, h, runs, size=28, colour=INK, bold=False, align="left",
      spacing=1.0, space_after=0):
    """A text box. `runs` is a string, a list of paragraphs, or a list of runs."""
    return {"kind": "text", "x": x, "y": y, "w": w, "h": h, "runs": runs,
            "size": size, "colour": colour, "bold": bold, "align": align,
            "spacing": spacing, "space_after": space_after}


def R(x, y, w, h, colour):
    return {"kind": "rect", "x": x, "y": y, "w": w, "h": h, "colour": colour}


def B(x, y, w, h, words, fill=WHITE, ink=INK, size=22, tail="left"):
    """A speech bubble.

    The tail points back at whoever is speaking, so the bubble reads as their words.
    "left" puts the tail on the bubble's left edge, for a speaker on the left.
    "down" puts it under the bubble, for a speaker below.
    """
    return {"kind": "bubble", "x": x, "y": y, "w": w, "h": h, "words": words,
            "fill": fill, "ink": ink, "size": size, "tail": tail}


def P(path, x, y, w, h):
    """A picture, cropped to fill its box."""
    return {"kind": "pic", "path": path, "x": x, "y": y, "w": w, "h": h}


def N(n):
    return {"kind": "num", "n": n}


def slides():
    out = []

    # 1 -- Title
    out.append({
        "bg": TEAL,
        "elements": [
            P(IMG / "logo.png", 0.9, 0.75, 1.0, 1.0),
            T(0.9, 2.0, 11.5, 1.6, "ChitChat", size=76, colour=WHITE, bold=True),
            T(0.9, 3.3, 11.5, 2.6, [
                [("For the tiffin centre owner who takes orders and cooks.", WHITE, False)],
                [("He says the order, and the phone remembers whose plate is whose.", GOLD, True)],
            ], size=30, spacing=1.25, space_after=10),
            T(0.9, 6.5, 11.5, 0.5, "Scaler × Wispr · India Runs on Voice · Finale",
              size=15, colour="#9ed8db"),
        ],
    })

    # 2 -- Problem
    # The owner is the man cooking at the tawa, top centre. "idli yaaru?" is his own
    # shout across the counter, so the tail points back at him.
    out.append({
        "bg": PAPER,
        "elements": [
            P(IMG / "before.png", 0, 0, 13.333, 5.0),
            B(5.5, 0.12, 4.0, 0.85, "idli yaaru?", fill=WHITE, ink=CHILI, size=25, tail="left"),
            R(0, 5.0, 13.333, 2.5, PAPER),
            T(0.9, 5.35, 11.5, 1.9,
              [[("One man takes orders, cooks, and remembers 200 orders a day in his head.", INK, True)]],
              size=32, spacing=1.2),
            N(2),
        ],
    })

    # 3 -- Solution
    # The same counter, calm now, with the owner's phone propped on it. The bubble is
    # the phone talking, so it sits above the phone with the tail pointing down at it.
    out.append({
        "bg": PAPER,
        "elements": [
            P(IMG / "after.png", 0, 0, 6.55, 7.5),
            R(6.55, 0, 6.783, 7.5, PAPER),
            B(1.55, 2.55, 3.1, 0.85, "Number 14, ready!", fill=TEAL, ink=WHITE, size=22, tail="down"),
            P(IMG / "queue14.png", 7.75, 1.5, 3.5, 2.28),
            T(6.95, 4.25, 5.9, 2.6, [
                [("He says the order. It gets a number.", INK, True)],
                [("He says ", INK, False), ("“fourteen ready”", CHILI, True),
                 (". The phone announces it.", INK, False)],
            ], size=21, spacing=1.2, space_after=8),
            N(3),
        ],
    })

    # 4 -- Problem and market
    out.append({
        "bg": PAPER,
        "elements": [
            T(0.9, 0.5, 11, 0.4, "PROBLEM AND MARKET OPPORTUNITY", size=15, colour=CHILI, bold=True),
            T(0.9, 1.0, 11.5, 0.9, "The owner is the bottleneck", size=40, colour=TEAL, bold=True),
            T(0.9, 2.1, 6.5, 4.6, [
                [("From the owner of my daily dosa place:", INK, True)],
                [("~200 orders a day", INK, False)],
                [("Open 7–11am, 6pm–12am", INK, False)],
                [("Shouts ", INK, False), ("“who ordered idli?”", CHILI, True),
                 (" when busy", INK, False)],
                [("Refused a POS: ", INK, False),
                 ("“printing tickets is too much work.”", CHILI, True)],
            ], size=25, spacing=1.15, space_after=15),
            R(7.8, 2.1, 4.6, 3.6, CREAM),
            T(8.2, 2.45, 3.8, 3.0, [
                [("~2.5M", TEAL, True)],
                [("small eateries in India", INK, False)],
                [("~95% without POS", TEAL, True)],
                [("RestaurantOS India Report. No official count exists.", INK, False)],
            ], size=23, spacing=1.15, space_after=11),
            N(4),
        ],
    })

    # 5 -- Competition and adoption
    out.append({
        "bg": PAPER,
        "elements": [
            T(0.9, 0.5, 11, 0.4, "COMPETITIVE EDGE AND ADOPTION POTENTIAL", size=15,
              colour=CHILI, bold=True),
            T(0.9, 1.0, 11.5, 0.8, "Today: memory, shouting, paper tokens", size=36,
              colour=TEAL, bold=True),
            R(0.9, 2.05, 3.75, 3.0, CREAM),
            T(1.2, 2.35, 3.15, 2.5, [
                [("Competitors", TEAL, True)],
                [("POS billing apps. QR ordering. Both add steps for one pair of hands.", INK, False)],
            ], size=21, spacing=1.12, space_after=10),
            R(4.95, 2.05, 3.75, 3.0, CREAM),
            T(5.25, 2.35, 3.15, 2.5, [
                [("Why switch here", TEAL, True)],
                [("Zero new steps. Hands-free. His language. Just a phone.", INK, False)],
            ], size=21, spacing=1.12, space_after=10),
            R(9.0, 2.05, 3.4, 3.0, CREAM),
            T(9.3, 2.35, 2.8, 2.5, [
                [("Hard to copy", TEAL, True)],
                [("Honest and thin today. Grows with each shop's menu, voice data and word of mouth.",
                  INK, False)],
            ], size=21, spacing=1.12, space_after=10),
            T(0.9, 5.45, 11.5, 1.7, [
                [("Adoption plan ", INK, True), ("(a plan, not a forecast)", MUTED, False)],
                [("My dosa place first. Then the nearby tiffin centres, in person.", INK, False)],
            ], size=24, spacing=1.15, space_after=10),
            N(5),
        ],
    })

    # 6 -- Why voice
    out.append({
        "bg": PAPER,
        "elements": [
            P(IMG / "hands.png", 0, 0, 13.333, 7.5),
            R(0, 4.3, 13.333, 3.2, PAPER),
            T(0.9, 4.6, 11.5, 2.2, [
                [("His hands are full of batter. He can't tap. He can talk.", TEAL, True)],
                [("Works in a Kannada, Telugu, Hindi and English mix — the way he actually speaks.",
                  INK, False)],
            ], size=30, spacing=1.2, space_after=12),
            N(6),
        ],
    })

    # 7 -- Technical depth
    out.append({
        "bg": PAPER,
        "elements": [
            T(0.9, 0.5, 11, 0.4, "TECHNICAL DEPTH AND RELEVANCE", size=15, colour=CHILI, bold=True),
            T(0.9, 1.0, 11.5, 0.8, "Speak → parse → number → announce", size=36, colour=TEAL, bold=True),
            T(0.9, 1.95, 11.5, 0.9,
              "One button, end to end. The number is spoken out loud, then called out when the plate is ready.",
              size=20, colour=INK),
            R(0.9, 2.85, 11.5, 3.9, CREAM),
            T(1.3, 3.1, 10.7, 3.4, [
                [("Built by us, not bought from an API:", TEAL, True)],
                [("· Fuzzy menu matching over 43 items and their aliases, in four languages", INK, False)],
                [("· A rule-based parser that runs first — the model only helps with words the rules miss", INK, False)],
                [("· Queue numbering for the shop's day, oldest first", INK, False)],
                [("· A voice command parser in plain code: “fourteen ready”, “next”, “cancel fourteen”", INK, False)],
                [("· Number words in Kannada, Telugu, Hindi and Tamil, and English to fifty", INK, False)],
                [("· Modifier parsing, so “less oil” stays with the dish it was said after", INK, False)],
                [("· A spoken reply for every failure, and a queue that never loses an order", INK, False)],
            ], size=20, spacing=1.08, space_after=7),
            N(7),
        ],
    })

    # 8 -- Risks
    out.append({
        "bg": PAPER,
        "elements": [
            T(0.9, 0.5, 11, 0.4, "RISKS AND CHALLENGES", size=15, colour=CHILI, bold=True),
            T(0.9, 1.0, 11.5, 0.8, "Each risk, and what we do about it", size=36, colour=TEAL, bold=True),
            T(0.9, 1.95, 2.7, 0.9, "API cost", size=23, colour=CHILI, bold=True),
            T(3.7, 1.95, 8.7, 0.9,
              "≈₹17 a day at 200 orders (our estimate). Open models next: IndicConformer.",
              size=21, colour=INK),
            T(0.9, 2.9, 2.7, 0.9, "Accuracy and noise", size=23, colour=CHILI, bold=True),
            T(3.7, 2.9, 8.7, 0.9,
              "Hold the mic close, read the order back, tap to fix. Voice enrolment next.",
              size=21, colour=INK),
            T(0.9, 3.85, 2.7, 0.9, "API goes down", size=23, colour=CHILI, bold=True),
            T(3.7, 3.85, 8.7, 0.9,
              "The rule-based parser still runs, and every failure gets a clear spoken line.",
              size=21, colour=INK),
            T(0.9, 4.8, 2.7, 0.9, "Consent", size=23, colour=CHILI, bold=True),
            T(3.7, 4.8, 8.7, 1.0,
              "Audio is only recorded while the owner holds the button. It goes to Sarvam, then is "
              "discarded — never written to disk. Only the text of the order is kept.",
              size=21, colour=INK, spacing=1.1),
            R(0.9, 5.95, 11.5, 1.15, CREAM),
            T(1.25, 6.15, 10.8, 0.8, [
                [("What we don't know yet: ", CHILI, True),
                 ("will he pay and how much, will he use it daily, how it holds up in a real rush.",
                  INK, False)],
            ], size=21, spacing=1.1),
            N(8),
        ],
    })

    return out
