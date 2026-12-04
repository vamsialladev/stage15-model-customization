import hashlib
from pathlib import Path

import pytest

from s15.seal import SealError, check, claim_single_scoring, read_pins

ROOT = Path(__file__).resolve().parents[1]


def setup(tmp_path: Path) -> tuple[Path, Path]:
    store = tmp_path / "store"
    store.mkdir()
    (store / "heldout_main.jsonl").write_bytes(b'{"id": "hm000"}\n')
    pins = tmp_path / "sealed.sha256"
    digest = hashlib.sha256(b'{"id": "hm000"}\n').hexdigest()
    pins.write_text(f"# comment\n{digest}  heldout_main.jsonl\n", encoding="utf-8")
    return store, pins


def test_check_passes_on_sealed_bytes(tmp_path: Path) -> None:
    store, pins = setup(tmp_path)
    assert list(check(store, pins)) == ["heldout_main.jsonl"]


def test_check_refuses_changed_or_missing(tmp_path: Path) -> None:
    store, pins = setup(tmp_path)
    (store / "heldout_main.jsonl").write_bytes(b'{"id": "hm001"}\n')
    with pytest.raises(SealError, match="not the sealed"):
        check(store, pins)
    (store / "heldout_main.jsonl").unlink()
    with pytest.raises(SealError, match="missing"):
        check(store, pins)


def test_single_scoring(tmp_path: Path) -> None:
    marker = tmp_path / "results" / "heldout-scored.json"
    claim_single_scoring(marker, "A", "abc")
    claim_single_scoring(marker, "C", "abc")
    with pytest.raises(SealError, match="scored once"):
        claim_single_scoring(marker, "A", "def")


def test_bad_pin_files(tmp_path: Path) -> None:
    p = tmp_path / "p"
    p.write_text("# nothing\n", encoding="utf-8")
    with pytest.raises(SealError, match="no pins"):
        read_pins(p)
    p.write_text("abc  file\n", encoding="utf-8")
    with pytest.raises(SealError, match="bad pin"):
        read_pins(p)


def test_committed_seal_lists_both_heldout_files() -> None:
    pins = read_pins(ROOT / "prereg" / "sealed.sha256")
    assert set(pins) == {"heldout_main.jsonl", "heldout_injection.jsonl"}
