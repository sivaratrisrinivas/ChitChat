"""The model may place a dish the rules missed. It may not rewrite a note."""
import pytest

from app.parsing import _keeps_our_notes


def lines(ticket):
    return [(i["item_id"], i["qty"], i["modifiers"]) for i in ticket["items"]]


OURS = [{"item_id": "idli", "qty": 2, "modifiers": ["less chutney"]}]


def test_the_same_notes_are_kept():
    theirs = [{"item_id": "idli", "qty": 2, "modifiers": ["less chutney"]}]
    assert _keeps_our_notes(OURS, theirs)


def test_a_note_changed_by_the_model_is_not_kept():
    # "less chutney" and "no chutney" are opposite dishes. The model got this wrong
    # once: it read "less chutney" as "no chutney" and the kitchen dropped the chutney.
    theirs = [{"item_id": "idli", "qty": 2, "modifiers": ["no chutney"]}]
    assert not _keeps_our_notes(OURS, theirs)


def test_a_note_the_model_dropped_is_not_kept():
    theirs = [{"item_id": "idli", "qty": 2, "modifiers": []}]
    assert not _keeps_our_notes(OURS, theirs)


def test_a_note_we_did_not_have_may_be_added():
    # The model is allowed to add a note to a dish we found with no note at all.
    ours = [{"item_id": "idli", "qty": 2, "modifiers": []}]
    theirs = [{"item_id": "idli", "qty": 2, "modifiers": ["extra chutney"]}]
    assert _keeps_our_notes(ours, theirs)


def test_a_dish_the_model_dropped_is_not_kept():
    theirs = []
    assert not _keeps_our_notes(OURS, theirs)
