"""Rule-based parser + code checks against the saved sample tickets, plus edge cases."""
import json
from pathlib import Path

import pytest

from app.parser_rules import detect_language, parse
from app.validate import OrderError, check_confirmed_order, check_ticket

SAMPLES = sorted((Path(__file__).parent.parent / "data" / "samples").iterdir())


def lines(ticket):
    return [(i["item_id"], i["qty"], i["modifiers"]) for i in ticket["items"]]


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda p: p.name)
def test_sample_matches_expected_ticket(sample):
    transcript = (sample / "transcript.txt").read_text(encoding="utf-8").strip()
    expected = json.loads((sample / "ticket.json").read_text(encoding="utf-8"))
    got = check_ticket(parse(transcript), None)
    assert got["table"] == expected["table"]
    assert lines(got) == lines(expected)
    assert [(u["heard_as"], u["qty"]) for u in got["unmatched"]] == \
           [(u["heard_as"], u["qty"]) for u in expected["unmatched"]]
    assert len(got["corrections"]) == len(expected["corrections"])


def test_self_correction_sets_quantity():
    got = check_ticket(parse("ek filter coffee, nahi, do"), 1)
    assert lines(got) == [("filter_coffee", 2, [])]


def test_cancel_removes_last_line():
    got = check_ticket(parse("do idli, ek vada, cancel"), 1)
    assert lines(got) == [("idli", 2, [])]


def test_de_do_is_not_two():
    got = check_ticket(parse("ek chai de do"), 3)
    assert lines(got) == [("tea", 1, [])]


def test_duplicates_merge():
    got = check_ticket(parse("ek masala dosa, do masala dosa"), 1)
    assert lines(got) == [("masala_dosa", 3, [])]


def test_table_falls_back_to_picker():
    assert parse("do idli", table=6)["table"] == 6


def test_unknown_llm_item_goes_to_unmatched():
    got = check_ticket({"items": [{"item_id": "biryani", "heard_as": "chicken biryani", "qty": 1}]}, 2)
    assert got["items"] == [] and got["unmatched"][0]["heard_as"] == "chicken biryani"


def test_llm_wrong_mapping_is_corrected_by_heard_as():
    got = check_ticket({"items": [{"item_id": "tea", "heard_as": "masala dose", "qty": 2}]}, 2)
    assert lines(got) == [("masala_dosa", 2, [])]


def test_out_of_range_qty_is_flagged():
    got = check_ticket({"items": [{"item_id": "idli", "heard_as": "idli", "qty": 50}]}, 2)
    assert got["items"][0]["flag"] and got["flags"]


def test_confirmed_order_rejects_bad_lines():
    with pytest.raises(OrderError):
        check_confirmed_order({"items": [{"item_id": "idli", "qty": 0}]})
    with pytest.raises(OrderError):
        check_confirmed_order({"items": [{"item_id": "pizza", "qty": 1}]})


def test_language_detection():
    assert detect_language("ಎರಡು ಮಸಾಲೆ ದೋಸೆ") == "kn"
    assert "hi" in detect_language("do masala dosa aur ek chai")


def test_mixed_script_dictate_output():
    # What Sarvam Dictate actually returned for a Kannada order (codemix mode).
    got = check_ticket(parse("Table 7, 2 ಮಸಾಲೆ ದೋಸೆ, ಈರುಳ್ಳಿ ಬೇಡ, 1 set ದೋಸೆ parcel, 3 filter coffee."), None)
    assert got["table"] == 7
    assert lines(got) == [("masala_dosa", 2, ["no onion"]), ("set_dosa", 1, ["parcel"]), ("filter_coffee", 3, [])]
    assert got["unmatched"] == []


def test_transliteration():
    from app.translit import to_latin
    assert to_latin("ದೋಸೆ") == "dose"
    assert to_latin("ಮೊಸರನ್ನ") == "mosaranna"


def test_llm_correction_replaces_instead_of_summing():
    raw = {"items": [{"item_id": "filter_coffee", "heard_as": "filter coffee", "qty": 1, "modifiers": []},
                     {"item_id": "filter_coffee", "heard_as": "filter coffee", "qty": 2, "modifiers": []}],
           "corrections": ["changed filter coffee qty 1 -> 2 (speaker said 'nahi, do')"]}
    assert lines(check_ticket(raw, 4)) == [("filter_coffee", 2, [])]


def test_mixed_script_notes():
    got = check_ticket(parse("Table 4. 2 मसाला डोसा, 1 filter coffee. नहीं नहीं, 2 filter coffee, 1 वड़ा, no चटनी।"), None)
    assert lines(got) == [("masala_dosa", 2, []), ("filter_coffee", 2, []), ("vada", 1, ["no chutney"])]
    assert len(got["corrections"]) == 1


# ---------------------------------------------------------------- Tamil and Telugu
# The first transcripts in each table are what Sarvam Dictate returned for our Bulbul test
# clips (tamil: vijay_ta_narration / gokul_ta_narration, telugu: kavitha_te_conversation /
# pooja_te_conversation), checked end to end through /waiter on 2026-11-28.

TAMIL = [
    ("Table 5, 2 மசாலா தோசை, 1 filter coffee, இல்ல 2 filter coffee.",
     5, [("masala_dosa", 2, []), ("filter_coffee", 2, [])]),
    ("Table 3, இட்லி 3, வடை 2, 1 பொங்கல் parcel.",
     3, [("idli", 3, []), ("vada", 2, []), ("pongal", 1, ["parcel"])]),
    ("Table 8, 1 rava dosai, 2 tea, சர்க்கரை வேண்டாம், 1 lemon rice.",
     8, [("rava_dosa", 1, []), ("tea", 2, ["no sugar"]), ("lemon_rice", 1, [])]),
    # romanised Tanglish, number words after the dish
    ("table aaru, idli rendu, vadai onnu, thayir sadam rendu parcel",
     6, [("idli", 2, []), ("vada", 1, []), ("curd_rice", 2, ["parcel"])]),
    # Tamil script number words
    ("டேபிள் நாலு, ரெண்டு மசாலா தோசை, ஒரு காபி",
     4, [("masala_dosa", 2, []), ("filter_coffee", 1, [])]),
]

TELUGU = [
    ("Table 2, 2 మసాలా దోస, 1 filter coffee కాదు, 3 filter coffee.",
     2, [("masala_dosa", 2, []), ("filter_coffee", 3, [])]),
    ("table 7, idli 2, vada 1, ఒక upma parcel.",
     7, [("idli", 2, []), ("vada", 1, []), ("upma", 1, ["parcel"])]),
    ("table 4, 1 plain dosa, chutney వద్దు, 2 tea, 1 పెరుగన్నం.",
     4, [("plain_dosa", 1, ["no chutney"]), ("tea", 2, []), ("curd_rice", 1, [])]),
    # romanised, number words after the dish
    ("table moodu, dosa rendu, perugu annam okati, tea naalugu chakkera vaddu",
     3, [("plain_dosa", 2, []), ("curd_rice", 1, []), ("tea", 4, ["no sugar"])]),
    # Telugu script number words
    ("టేబుల్ ఐదు, రెండు ఇడ్లీ, ఒక మసాలా దోశ",
     5, [("idli", 2, []), ("masala_dosa", 1, [])]),
]


@pytest.mark.parametrize("transcript,table,want", TAMIL + TELUGU, ids=lambda v: v if isinstance(v, str) else "")
def test_tamil_and_telugu_orders(transcript, table, want):
    got = check_ticket(parse(transcript), None)
    assert got["table"] == table
    assert lines(got) == want
    assert got["unmatched"] == []


def test_tamil_and_telugu_remove_words():
    # "vendaam" (Tamil) and "vaddu" (Telugu) on their own remove the last dish, like "beda".
    assert lines(check_ticket(parse("rendu idli, oru vadai, vendaam"), 1)) == [("idli", 2, [])]
    assert lines(check_ticket(parse("రెండు ఇడ్లీ, ఒక వడ, వద్దు"), 1)) == [("idli", 2, [])]


def test_tamil_and_telugu_corrections():
    got = check_ticket(parse("oru coffee, illa, rendu coffee"), 1)
    assert lines(got) == [("filter_coffee", 2, [])] and len(got["corrections"]) == 1
    got = check_ticket(parse("oka tea, kaadu, moodu tea"), 1)
    assert lines(got) == [("tea", 3, [])] and len(got["corrections"]) == 1


def test_one_more_is_not_an_item():
    # Tamil மோர் (buttermilk) reads "mor"; English "one more" must not become buttermilk.
    assert lines(check_ticket(parse("one more filter coffee"), 1)) == [("filter_coffee", 1, [])]


def test_language_detection_tamil_telugu():
    assert detect_language("இட்லி 3, வடை 2") == "ta"
    assert detect_language("ఇడ్లీ రెండు") == "te"
    assert detect_language("Table 5, 2 மசாலா தோசை") == "en+ta"
    assert "te" in detect_language("dosa rendu, chutney vaddu")


def test_transliteration_tamil_telugu():
    from app.translit import to_latin
    assert to_latin("இட்லி") == "idli"            # Tamil stop voiced after a vowel
    assert to_latin("வடை") == "vadai"
    assert to_latin("மசாலா") == "masaalaa"         # ச between vowels is "s"
    assert to_latin("ஊத்தப்பம்") == "uuttappam"     # doubled letters stay voiceless
    assert to_latin("సాంబార్") == "saanbaar"
    assert to_latin("దోశ") == "dosha"


def test_short_script_words_still_match():
    # Two-letter script words: Tamil டீ (tea) and Telugu వడ (vada).
    assert lines(check_ticket(parse("ரெண்டு டீ"), 1)) == [("tea", 2, [])]
    assert lines(check_ticket(parse("ఒక వడ"), 1)) == [("vada", 1, [])]


def test_a_word_inside_a_dish_name_is_not_that_dish():
    # "paneer dosa" contains "neer dosa" and looks like "paper dosa"; it is neither.
    got = check_ticket(parse("ek paneer dosa, do chai"), 1)
    assert lines(got) == [("tea", 2, [])]
    assert [u["heard_as"] for u in got["unmatched"]] == ["paneer dosa"]
    # spelling variants and Tamil voicing still match
    assert lines(check_ticket(parse("ek masala thosai, do idly, ek wada"), 1)) == \
        [("masala_dosa", 1, []), ("idli", 2, []), ("vada", 1, [])]
