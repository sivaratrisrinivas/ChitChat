"""One entry point for turning a transcript into a checked ticket.

Strategy (decided 2026-11-28 after testing sarvam-105b on our sample orders):
rules first, AI assist. The rule parser runs on every transcript. If it
accounts for every word, its ticket is used. If it leaves unmatched or unknown
words (typical of messy speech-to-text) and a key is set, the LLM parses too,
and the ticket with fewer unmatched lines wins (ties go to the rules).
Both results pass the same code checks, and prices come from the menu.
"""
from __future__ import annotations

import logging

from . import parser_rules
from .config import key_set
from .menu import get_menu
from .validate import check_ticket

log = logging.getLogger("chitchat.parsing")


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


def _needs_ai(raw: dict, ticket: dict) -> bool:
    return bool(ticket["unmatched"] or raw.get("unknown") or not ticket["items"])


async def parse_transcript(transcript: str, table: int | None) -> dict:
    raw = parser_rules.parse(transcript, table)
    ticket, parser = check_ticket(raw, table), "rules"

    if key_set() and _needs_ai(raw, ticket):
        from .voice.llm import default_parser
        llm = default_parser()
        try:
            ai_ticket = check_ticket(await llm.parse(transcript, table), table)
            ai_ticket["table"] = ai_ticket["table"] or ticket["table"]
            better = (len(ai_ticket["unmatched"]) < len(ticket["unmatched"])
                      or (not ticket["items"] and ai_ticket["items"]))
            if better:
                ticket, parser = ai_ticket, llm.name
            else:
                parser = "rules (AI checked)"
        except Exception as e:      # any AI failure: keep the rules ticket
            log.warning("LLM parse failed, using rules: %s", e)
            parser = "rules (AI unavailable)"

    priced, total = get_menu().price_lines(ticket["items"])
    ticket["items"] = priced
    ticket["total"] = total
    ticket["parser"] = parser
    ticket["language"] = parser_rules.detect_language(transcript)
    return ticket
