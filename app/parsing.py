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
    """What the cook hears before confirming. Totals come from the menu."""
    menu = get_menu()
    priced, total = menu.price_lines(items)
    parts = []
    for line in priced:
        part = f"{line['qty']} {line['name'].split(' (')[0]}"
        if line.get("modifiers"):
            part += ", " + ", ".join(line["modifiers"])
        parts.append(part)
    # There are no tables in this shop, so the readback never names one.
    head = f"Table {table}." if table else "Order."
    body = "; ".join(parts) if parts else "No items."
    return f"{head} {body}. Total {total} rupees."


def _needs_ai(raw: dict, ticket: dict) -> bool:
    return bool(ticket["unmatched"] or raw.get("unknown") or not ticket["items"])


def _keeps_our_notes(ours: list[dict], theirs: list[dict]) -> bool:
    """True when the AI ticket did not change a note the rules understood.

    A note is a precise instruction - "less chutney" and "no chutney" are opposite
    dishes - and the rules read it from a fixed table. The model is good at placing a
    dish the rules missed, but it is not allowed to rewrite what the cook said about
    one. When the two disagree on a note, ours stands.

    A dish we found with no note at all is left open: the model may add one.
    """
    their_notes = {line["item_id"]: tuple(sorted(line.get("modifiers", []))) for line in theirs}
    for line in ours:
        ours_notes = tuple(sorted(line.get("modifiers", [])))
        if not ours_notes:
            continue                        # we had no note; the model may add one
        if their_notes.get(line["item_id"]) != ours_notes:
            return False
    return True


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
            if better and not _keeps_our_notes(ticket["items"], ai_ticket["items"]):
                # The model rewrote a note the rules understood. Ours stands: a note
                # the cook gave is not the model's to change.
                parser = "rules (AI disagreed on a note)"
            elif better:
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
