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
