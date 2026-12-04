"""The seal (ADR 0004): held-out files are checked by SHA-256 before scoring, and scored only once.

`prereg/sealed.sha256` lists "<sha256>  <file name>" lines. The scorer calls `check` with the store folder, then
`claim_single_scoring` with a marker path inside the public repo's results; a second claim is refused, so the held-out
step cannot be quietly repeated after seeing a result.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path


class SealError(RuntimeError):
    pass


def read_pins(pin_file: Path) -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in pin_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        digest, name = line.split(maxsplit=1)
        if len(digest) != 64:
            raise SealError(f"bad pin line: {line!r}")
        pins[name.lstrip("*")] = digest
    if not pins:
        raise SealError("no pins")
    return pins


def check(store: Path, pin_file: Path) -> dict[str, str]:
    """Every pinned file exists in the store and matches its hash; returns the pins."""
    pins = read_pins(pin_file)
    for name, expected in pins.items():
        path = store / name
        if not path.is_file():
            raise SealError(f"sealed file missing: {name}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise SealError(f"{name}: SHA-256 {actual} is not the sealed {expected}")
    return pins


def claim_single_scoring(marker: Path, arm: str, commit: str) -> None:
    """Record that held-out scoring for an arm has started. Refuses if it already has."""
    data: dict[str, dict[str, str]] = {}
    if marker.exists():
        data = json.loads(marker.read_text(encoding="utf-8"))
    if arm in data:
        raise SealError(f"held-out already scored for arm {arm!r} at {data[arm]['started']}; it is scored once")
    data[arm] = {"started": datetime.now(UTC).isoformat(timespec="seconds"), "commit": commit}
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
