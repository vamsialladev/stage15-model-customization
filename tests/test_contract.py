import json

import pytest

from s15.contract import parse_service_answer, parse_triage_answer, render_service_answer


def test_valid_answer_parses() -> None:
    p = parse_service_answer('{"service": "hotel", "slots": {"hotel-area": "north", "hotel-stars": "4"}}')
    assert p.valid and p.service == "hotel" and p.slots == {"hotel-area": "north", "hotel-stars": "4"}


def test_empty_slots_are_valid() -> None:
    assert parse_service_answer('{"service": "taxi", "slots": {}}').valid


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "empty"),
        ('```json\n{"service": "hotel", "slots": {}}\n```', "not_a_bare_json_object"),
        ('{"service": "hotel", "slots": {}} I hope this helps', "not_a_bare_json_object"),
        ('Sure! {"service": "hotel", "slots": {}}', "not_a_bare_json_object"),
        ('{"service": "hotel"}', "wrong_keys"),
        ('{"service": "hotel", "slots": {}, "note": "x"}', "wrong_keys"),
        ('{"service": "spa", "slots": {}}', "unknown_service"),
        ('{"service": "hotel", "slots": []}', "slots_not_object"),
        ('{"service": "hotel", "slots": {"train-day": "monday"}}', "slot_not_of_service"),
        ('{"service": "hotel", "slots": {"hotel-stars": 4}}', "slot_value_not_string"),
        ('{"service": "hotel", "slots": {}', "json_error"),  # cut off mid-object, as a 128-token limit can
        ("{not json}", "json_error"),
    ],
)
def test_invalid_answers_are_invalid_and_never_read_out(text: str, reason: str) -> None:
    p = parse_service_answer(text)
    assert not p.valid
    assert p.reason == reason
    assert p.service is None


def test_triage_contract() -> None:
    assert parse_triage_answer('{"label": "safety"}').label == "safety"
    # Stage 12's lesson: the right label followed by help text is invalid; the label is not read out.
    bad = parse_triage_answer('{"label": "safety"}\nPlease call 911 now.')
    assert not bad.valid and bad.label is None
    assert not parse_triage_answer('{"label": "spa"}').valid
    assert not parse_triage_answer('{"label": "safety", "x": 1}').valid
    assert not parse_triage_answer("[]").valid


def test_render_is_canonical_and_round_trips() -> None:
    text = render_service_answer("train", {"train-day": "monday", "train-departure": "ely"})
    assert text == '{"service": "train", "slots": {"train-day": "monday", "train-departure": "ely"}}'
    assert parse_service_answer(text).valid
    assert json.loads(text)["slots"] == {"train-day": "monday", "train-departure": "ely"}
    with pytest.raises(ValueError):
        render_service_answer("spa", {})
