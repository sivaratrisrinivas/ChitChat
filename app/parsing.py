"""One entry point for turning a transcript into a checked ticket.

With a key, an LLM parser runs first (slice 3); without one, or if it fails,
the rule-based parser runs. Either way the result goes through the same
code checks, and prices are attached from the menu.
"""
from __future__ import annotations

from . import parser_rules
from .menu import get_menu
from .validate import check_ticket


def readback_text(table: int | None, items: list[dict]) -> str:
    """What the waiter hears before confirming. Totals come from the menu."""
    menu = get_menu()
    priced, total = menu.price_lines(items)
    parts = []
    for line in priced:
        part = f"{line['qty']} {line['name'].split(' (')[0]}"
        if line.get("modifiers"):
            part += ", " + ", ".join(line["modifiers"])
        parts.append(part)
    head = f"Table {table}." if table else "Order."
    body = "; ".join(parts) if parts else "No items."
    return f"{head} {body}. Total {total} rupees."


async def parse_transcript(transcript: str, table: int | None) -> dict:
    raw, parser = parser_rules.parse(transcript, table), "rules"
    ticket = check_ticket(raw, table)
    priced, total = get_menu().price_lines(ticket["items"])
    ticket["items"] = priced
    ticket["total"] = total
    ticket["parser"] = parser
    ticket["language"] = parser_rules.detect_language(transcript)
    return ticket
