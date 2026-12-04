"""The registration and its amendments are exactly the pinned bytes (the same check CI's Repo guard runs with
sha256sum): an edit to a registered file fails here before it can be merged."""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_registered_files_match_their_pins() -> None:
    lines = (ROOT / "prereg" / "pins.sha256").read_text(encoding="utf-8").splitlines()
    pins = [line.split(maxsplit=1) for line in lines if line.strip()]
    assert any(name == "docs/preregistration.md" for _, name in pins)
    for digest, name in pins:
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name


def test_amendments_are_all_pinned() -> None:
    pinned = {line.split(maxsplit=1)[1] for line in (ROOT / "prereg" / "pins.sha256").read_text().splitlines() if line}
    for path in (ROOT / "prereg").glob("amendment-*.md"):
        assert f"prereg/{path.name}" in pinned, path.name
