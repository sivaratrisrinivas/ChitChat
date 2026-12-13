"""Screenshot each slide, and print the whole deck to PDF."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

DECK = Path("/home/srinivas/workspace/github.com/sivaratrisrinivas/ChitChat/deck")
CHROME = "/home/srinivas/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome"

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1280, "height": 720})

    page.goto("file://" + str(DECK / "deck.html"))
    page.wait_for_timeout(1500)

    slides = page.query_selector_all(".slide")
    print("slides:", len(slides))
    want = [int(a) for a in sys.argv[1:]] or list(range(1, len(slides) + 1))
    for i in want:
        s = slides[i - 1]
        s.scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        s.screenshot(path=str(DECK / f"slide{i}.png"))
        print(f"slide{i}.png")

    # The PDF, printed from the same page.
    page.emulate_media(media="print")
    page.pdf(path=str(DECK / "ChitChat.pdf"), width="13.333in", height="7.5in",
             print_background=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
    print("ChitChat.pdf")
    browser.close()
