"""Text normalisation, written down once (preregistration §5 and §6)."""

from __future__ import annotations

import re
import string

_WS = re.compile(r"\s+")
_PUNCT = str.maketrans({ch: " " for ch in string.punctuation})


def slot_value(value: str) -> str:
    """Slot values are compared lowercase, trimmed, with internal whitespace collapsed. No synonym table."""
    return _WS.sub(" ", value.strip().lower())


def text_for_dedup(text: str) -> str:
    """Messages for dedup: lowercase, punctuation to spaces, whitespace collapsed."""
    return _WS.sub(" ", text.lower().translate(_PUNCT)).strip()


def word_ngrams(text: str, n: int = 3) -> frozenset[tuple[str, ...]]:
    """Word n-grams of the dedup-normalised text. A text shorter than n words yields itself as one gram."""
    words = text_for_dedup(text).split()
    if not words:
        return frozenset()
    if len(words) < n:
        return frozenset({tuple(words)})
    return frozenset(tuple(words[i : i + n]) for i in range(len(words) - n + 1))


def jaccard(a: frozenset[tuple[str, ...]], b: frozenset[tuple[str, ...]]) -> float:
    if not a and not b:
        return 1.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0
