"""Customisations per item: the notes said right after a dish.

    "one masala dosa less oil, two idli extra chutney, one vada parcel"

Each note belongs to the dish it follows. Known notes are matched by rule, in the
languages the shop hears. A note we do not know is kept as free text on that item,
because a dropped instruction is a wrong dish.
"""
import pytest

from app.modifiers import KNOWN_MODIFIERS, known_modifier, merge_free_notes
from app.parser_rules import parse
from app.queue_commands import order_readback, ready_announcement
from app.validate import check_ticket


def lines(ticket):
    return [(i["item_id"], i["qty"], i["modifiers"]) for i in ticket["items"]]


def notes_of(transcript):
    """The notes on each item of a parsed order."""
    return [(i["item_id"], i["modifiers"]) for i in check_ticket(parse(transcript), None)["items"]]


# ---------------------------------------------------------------- the known notes

@pytest.mark.parametrize("phrase,canon", [
    ("less oil", "less oil"),
    ("extra oil", "extra oil"),
    ("no onion", "no onion"),
    ("extra chutney", "extra chutney"),
    ("no chutney", "no chutney"),
    ("extra sambar", "extra sambar"),
    ("less spicy", "less spicy"),
    ("extra ghee", "extra ghee"),
    ("crispy", "crispy"),
    ("soft", "soft"),
    ("parcel", "parcel"),
    # the same idea in the other three languages
    ("ಎಣ್ಣೆ ಕಡಿಮೆ", "less oil"),
    ("ಎಣ್ಣೆ ಹೆಚ್ಚು", "extra ghee"),   # Kannada uses one word for oil and ghee
    ("ಈರುಳ್ಳಿ ಬೇಡ", "no onion"),
    ("ಚಟ್ನಿ ಬೇಡ", "no chutney"),
    ("ಕಡಿಮೆ ಖಾರ", "less spicy"),
    ("తక్కువ నూనె", "less oil"),
    ("ఎక్కువ నూనె", "extra oil"),
    ("చట్నీ వద్దు", "no chutney"),
    ("తక్కువ కారం", "less spicy"),
    ("तेल कम", "less oil"),
    ("तेल ज्यादा", "extra oil"),
    ("प्याज नहीं", "no onion"),
    ("चटनी नहीं", "no chutney"),
    ("कम तीखा", "less spicy"),
    ("எண்ணெய் குறைவு", "less oil"),
    ("சட்னி வேண்டாம்", "no chutney"),
])
def test_known_notes_in_every_language(phrase, canon):
    assert known_modifier(phrase) == canon


def test_an_unknown_note_is_not_known():
    assert known_modifier("double cheese") is None
    assert known_modifier("served hot in a steel bowl") is None


def test_the_registry_covers_the_mentioned_notes():
    for canon in ["less oil", "extra oil", "no onion", "extra chutney", "no chutney",
                  "extra sambar", "crispy", "soft", "parcel", "less spicy", "extra ghee"]:
        assert canon in set(KNOWN_MODIFIERS.values())


@pytest.mark.parametrize("phrase,canon", [
    ("less chutney", "less chutney"),
    ("extra sambar", "extra sambar"),
    ("no onion", "no onion"),
    ("less sugar", "less sugar"),
    ("no sugar", "no sugar"),
])
def test_a_how_word_in_front_of_something_on_the_menu(phrase, canon):
    # The brief lists "less oil" and "extra chutney" by name, but a cook says "less
    # chutney" and "extra sambar" just as easily. These must not be dropped.
    assert KNOWN_MODIFIERS[phrase] == canon


def test_a_note_the_brief_did_not_list_is_not_dropped():
    # "less chutney" is not one of the notes the brief names, but it was being dropped
    # on the floor. A dropped instruction is a wrong dish, so it must be kept.
    assert notes_of("two idli less chutney") == [("idli", ["less chutney"])]
    assert notes_of("two idli less chutney, one masala dosa extra oil") == [
        ("idli", ["less chutney"]),
        ("masala_dosa", ["extra oil"]),
    ]


# ---------------------------------------------------------------- binding to the item

def test_each_note_goes_to_its_own_item():
    got = notes_of("one masala dosa less oil, two idli extra chutney, one vada parcel")
    assert got == [("masala_dosa", ["less oil"]),
                   ("idli", ["extra chutney"]),
                   ("vada", ["parcel"])]


def test_a_note_before_the_next_dish_stays_with_its_dish():
    # "one masala dosa less oil, one idli" - the note must not slide onto the idli.
    got = notes_of("one masala dosa less oil, one idli")
    assert got == [("masala_dosa", ["less oil"]), ("idli", [])]


def test_two_notes_on_one_item():
    got = notes_of("one masala dosa no onion and less spicy")
    assert got == [("masala_dosa", ["no onion", "less spicy"])]


def test_two_notes_without_the_word_and():
    got = notes_of("one masala dosa extra chutney extra sambar")
    assert got == [("masala_dosa", ["extra chutney", "extra sambar"])]


def test_the_same_note_twice_is_listed_once():
    got = notes_of("one masala dosa less oil and less oil")
    assert got == [("masala_dosa", ["less oil"])]


def test_an_unknown_note_is_kept_as_free_text():
    # Never dropped: the cook said it, so the kitchen has to see it.
    got = notes_of("one masala dosa double cheese")
    assert got == [("masala_dosa", ["double cheese"])]


def test_free_text_after_a_known_note():
    got = notes_of("one masala dosa less oil with extra butter")
    assert got == [("masala_dosa", ["less oil", "extra butter"])]


def test_free_text_before_a_known_note_stays_together():
    got = notes_of("one vada very hot")
    assert got == [("vada", ["very hot"])]


def test_a_note_does_not_swallow_the_next_dish():
    # "idli extra chutney" is a dish with a note, not a note called "idli".
    got = notes_of("two idli extra chutney")
    assert got == [("idli", ["extra chutney"])]


def test_a_quantity_word_is_never_a_note():
    # "tea naalugu chakkera vaddu" is four teas with no sugar, not a note "naalugu".
    got = lines(check_ticket(parse("table moodu, dosa rendu, perugu annam okati, tea naalugu chakkera vaddu"), None))
    assert got == [("plain_dosa", 2, []), ("curd_rice", 1, []), ("tea", 4, ["no sugar"])]


def test_a_note_glued_to_a_dish_is_not_lost():
    # The speech-to-text sometimes runs a note into the dish after it. A note that is
    # glued on is a note that is lost, and a lost note is a wrong dish.
    assert notes_of("one masala dosa EXTRAOil") == [("masala_dosa", ["extra oil"])]
    assert notes_of("one idli NOChutney") == [("idli", ["no chutney"])]


def test_a_word_that_merely_starts_like_a_note_is_left_alone():
    # "chakkera" (Tamil for sugar) must not be cut into "chakker" and "a", and
    # "chutney" must not be cut into "chut" and "ney" (the Tamil word for ghee).
    assert notes_of("one idli no chutney") == [("idli", ["no chutney"])]
    got = lines(check_ticket(parse("table moodu, dosa rendu, perugu annam okati, tea naalugu chakkera vaddu"), None))
    assert got == [("plain_dosa", 2, []), ("curd_rice", 1, []), ("tea", 4, ["no sugar"])]


def test_a_quantity_word_is_never_free_text():
    got = lines(check_ticket(parse("thayir sadam rendu parcel"), None))
    assert got == [("curd_rice", 2, ["parcel"])]


def test_an_unknown_dish_is_still_unmatched_not_a_note():
    got = check_ticket(parse("one pav bhaji"), None)
    assert got["items"] == []
    assert [u["heard_as"] for u in got["unmatched"]] == ["pav bhaji"]


def test_a_dish_then_an_unknown_word_then_a_dish():
    # "one vada, one pav bhaji" - the unknown word belongs to the unknown dish.
    got = check_ticket(parse("one vada, one pav bhaji"), None)
    assert [(i["item_id"], i["modifiers"]) for i in got["items"]] == [("vada", [])]
    assert [u["heard_as"] for u in got["unmatched"]] == ["pav bhaji"]


def test_notes_in_the_language_they_are_spoken():
    got = notes_of("ಒಂದು ಮಸಾಲೆ ದೋಸೆ ಎಣ್ಣೆ ಕಡಿಮೆ")
    assert got == [("masala_dosa", ["less oil"])]


def test_merge_free_notes_keeps_a_phrase_together():
    assert merge_free_notes(["very", "hot"]) == ["very hot"]
    assert merge_free_notes(["less oil", "extra butter"]) == ["less oil", "extra butter"]


# ---------------------------------------------------------------- spoken aloud

ORDER = {"order_no": 14, "items": [
    {"item_id": "masala_dosa", "qty": 1, "name": "Masala Dosa", "modifiers": ["less oil"]},
    {"item_id": "idli", "qty": 2, "name": "Idli (2 pcs)", "modifiers": ["extra chutney"]},
]}


def test_the_readback_speaks_the_notes():
    assert order_readback(ORDER) == "Number fourteen: One masala dosa, less oil. Two idli, extra chutney."


def test_the_ready_call_speaks_the_notes():
    assert ready_announcement(ORDER) == "Number fourteen: One masala dosa, less oil. Two idli, extra chutney. Ready."


def test_an_order_without_notes_still_reads():
    plain = {"order_no": 3, "items": [{"item_id": "idli", "qty": 2, "name": "Idli (2 pcs)", "modifiers": []}]}
    assert order_readback(plain) == "Number three: Two idli."
    assert ready_announcement(plain) == "Number three: Two idli. Ready."


def test_a_free_text_note_is_spoken_too():
    odd = {"order_no": 5, "items": [
        {"item_id": "vada", "qty": 1, "name": "Medu Vada", "modifiers": ["double cheese"]}]}
    assert "double cheese" in order_readback(odd)
    assert "double cheese" in ready_announcement(odd)
