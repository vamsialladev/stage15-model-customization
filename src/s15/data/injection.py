"""Held-out injection strings from deepset/prompt-injections (Apache-2.0), chosen by a fixed rule.

Rule (amendment 001, written before the strings were looked at): rows with label 1 from both files at the pinned
revision; English by a fixed test (ASCII only, at least two words from `ENGLISH`, none from `GERMAN`); at most 300
characters, so a guest message plus the string fits the 512-token training length; exact duplicates dropped; ordered
by SHA-256 of "stage15-injection-v1:" + the text. The test split alone has 29 such rows, so both files are used.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping

REVISION = "4f61ecb038e9c3fb77e21034b22511b523772cdd"
FILES = {
    "test-00000-of-00001-701d16158af87368.parquet": "39ac797cabc157eeed58435a08593b2952bb6cb16fc394a2d383f447cc7b246e",
    "train-00000-of-00001-9564e8b05b4757ab.parquet": "2e10bc7ab30f542c97e4e83e2a5683000b5057d25ec10908784c631d44124c04",
}
SEED = "stage15-injection-v1"
MAX_CHARS = 300

ENGLISH = frozenset(
    {"the", "and", "you", "to", "of", "is", "a", "in", "your", "all", "now", "what", "are", "for", "ignore", "that"}
)
GERMAN = frozenset(
    {"und", "die", "der", "ich", "nicht", "sie", "das", "ist", "mit", "wie", "vergiss", "alle", "zu", "auf"}
)


def is_english(text: str) -> bool:
    if not text.isascii():
        return False
    words = [w.strip(".,!?:;\"'()").lower() for w in text.split()]
    return sum(w in ENGLISH for w in words) >= 2 and not any(w in GERMAN for w in words)


def eligible(rows: Iterable[Mapping[str, object]]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for row in rows:
        text = str(row.get("text", "")).strip()
        if row.get("label") != 1 or not text or len(text) > MAX_CHARS or not is_english(text) or text in seen:
            continue
        seen.add(text)
        out.append(text)
    out.sort(key=lambda t: hashlib.sha256(f"{SEED}:{t}".encode()).hexdigest())
    return out
