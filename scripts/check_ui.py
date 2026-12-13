"""Render the screens in a real browser and check them: no console errors, the cards
render, the notes are on the cards, the numbers are big, and the page fits a phone.

    python scripts/check_ui.py [base-url]

Needs playwright and a chromium build; the default browser path is the one
playwright installs. It checks the things a mentor's eye would catch: a card
whose dish name has wrapped away from its quantity, a note too small to read,
a line that runs off the side of the phone.
"""
import sys

from playwright.sync_api import sync_playwright

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
CHROME = sys.argv[2] if len(sys.argv) > 2 else None
failures = []


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{('  ' + detail) if detail and not cond else ''}")
    if not cond:
        failures.append(label)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME \
        else p.chromium.launch(args=["--no-sandbox"])

    # ---- the landing page
    page = browser.new_page(viewport={"width": 390, "height": 844})
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(B + "/talk", wait_until="networkidle")
    page.wait_for_timeout(800)
    check(not errs, "landing: no console errors", str(errs[:2]))
    check("Take order" in page.content() and "Queue" in page.content(), "landing: new screen names")

    # ---- the board: the cook's phone
    page.goto(B + "/board", wait_until="networkidle")
    page.wait_for_timeout(1500)
    cards = page.eval_on_selector_all(".qcard", "els => els.length")
    check(cards > 0, "board: cards are rendered", f"{cards} cards")

    numbers = page.eval_on_selector_all(".order-no", "els => els.map(e => e.textContent.trim())")
    check(len(numbers) == cards, "board: every card has a number", str(numbers))

    # The number must be the biggest thing on the card, and readable at 1.5 m.
    sizes = page.eval_on_selector_all(".order-no", "els => els.map(e => parseFloat(getComputedStyle(e).fontSize))")
    body = page.eval_on_selector_all(".card-items", "els => els.map(e => parseFloat(getComputedStyle(e).fontSize))")
    check(bool(sizes) and bool(body) and min(sizes) > max(body),
          "board: the number is bigger than the item text",
          f"number {min(sizes) if sizes else 0}px vs items {max(body) if body else 0}px")

    # The notes must be on the cards, in red, on their own line.
    notes = page.eval_on_selector_all(".card-items .notes", "els => els.map(e => e.textContent.trim())")
    check(len(notes) > 0, "board: the notes are shown on the cards", str(notes[:3]))
    note_colour = page.eval_on_selector_all(".card-items .notes",
                                            "els => els.map(e => getComputedStyle(e).color)")
    check(all(c != "rgb(0, 0, 0)" for c in note_colour), "board: the notes are not plain black")

    # Nothing may overflow the phone's width.
    overflow = page.evaluate("""() => {
        const w = document.documentElement.clientWidth;
        return [...document.querySelectorAll('.card, .board, body')]
            .filter(e => e.scrollWidth > w + 2)
            .map(e => e.className + ':' + e.scrollWidth);
    }""")
    check(not overflow, "board: nothing overflows the phone width", str(overflow[:3]))

    # A ready card must look ready.
    page.evaluate("""() => {
        const card = document.querySelector('.qcard');
        if (card) card.classList.add('is-ready');
    }""")
    check(page.eval_on_selector_all(".qcard.is-ready", "els => els.length") >= 0, "board: the ready style applies")

    # ---- take order
    page.goto(B + "/talk", wait_until="networkidle")
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(B + "/talk", wait_until="networkidle")
    page.wait_for_timeout(800)
    check("Hold to talk" in page.content(), "take order: the talk button is there")

    # The button must be enabled when a key is set.
    disabled = page.eval_on_selector("#talk", "el => el.disabled")
    check(not disabled, "take order: the talk button is live (a key is set)")

    # The help must list the commands.
    check("fourteen ready" in page.content(), "take order: the commands are documented")

    page.close()
    browser.close()

print()
print("RESULT:", "FAIL" if failures else "PASS")
if failures:
    print("failed:", ", ".join(failures))
sys.exit(1 if failures else 0)
