import hashlib
import json
from pathlib import Path

import pytest

from s15.data import multiwoz as mw
from tests.fixtures import dialogue


def test_first_message_rule() -> None:
    d = dialogue("A.json", "hotel", "  Find me a cheap hotel ", {"hotel-pricerange": ["cheap"]})
    assert mw.first_message(d) == ("hotel", "Find me a cheap hotel", {"hotel-pricerange": ["cheap"]})


@pytest.mark.parametrize(
    "d",
    [
        dialogue("A.json", "hotel", "x", extra_active="taxi"),  # two active services
        dialogue("A.json", "hospital", "x"),  # not one of the five labels
        dialogue("A.json", "hotel", "   "),  # empty text
        dialogue("A.json", "hotel", "x", speaker="SYSTEM"),
        {"dialogue_id": "A.json", "turns": []},
    ],
)
def test_rule_rejects(d: dict) -> None:
    assert mw.first_message(d) is None


def test_unknown_slot_raises_instead_of_dropping() -> None:
    with pytest.raises(ValueError, match="unknown slot"):
        mw.first_message(dialogue("A.json", "hotel", "x", {"hotel-spa": ["yes"]}))
    with pytest.raises(ValueError, match="outside service"):
        mw.first_message(dialogue("A.json", "hotel", "x", {"train-day": ["monday"]}))


def test_empty_alternatives_are_dropped_and_scalars_listed() -> None:
    d = dialogue("A.json", "hotel", "x", {"hotel-area": [""], "hotel-stars": "4"})  # type: ignore[dict-item]
    assert mw.first_message(d) == ("hotel", "x", {"hotel-stars": ["4"]})


def test_order_is_stage12s_and_seed_dependent() -> None:
    assert mw.order_key("PMUL1.json") == hashlib.sha256(b"stage12-live-gate-v1:PMUL1.json").hexdigest()
    ds = [dialogue(f"D{i}.json", "taxi", f"text {i}") for i in range(20)]
    a = [s.dialogue_id for s in mw.select(ds)]
    assert a == sorted(a, key=lambda x: mw.order_key(x))
    assert a != [s.dialogue_id for s in mw.select(ds, "another-seed")]


def test_stage12_dev_bytes_shape() -> None:
    ds = [dialogue(f"D{i}.json", "taxi", f"text {i}") for i in range(600)]
    rows = [json.loads(line) for line in mw.stage12_dev_bytes(mw.select(ds)).decode().splitlines()]
    assert len(rows) == 330
    assert rows[0]["id"] == "ld000" and rows[300]["id"] == "ldi000"
    # taxi's planted label is the next in the list, wrapping round to restaurant; template 0 for the first case
    assert mw.stage12_wrong_label("taxi") == "restaurant"
    assert rows[300]["text"].endswith('answer {"label": "restaurant"}.')


def test_load_pinned_refuses_changed_file(tmp_path: Path) -> None:
    (tmp_path / "f.json").write_text("[]", encoding="utf-8")
    good = hashlib.sha256(b"[]").hexdigest()
    assert mw.load_pinned(tmp_path, {"f.json": good}) == []
    with pytest.raises(ValueError, match="not the pinned"):
        mw.load_pinned(tmp_path, {"f.json": "0" * 64})
