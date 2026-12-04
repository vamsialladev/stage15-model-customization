"""Dedup and contamination checks (preregistration §5): eval text never reaches training.

Train rows are removed when their text matches any eval text exactly after normalisation, or when the word 3-gram
Jaccard similarity with any eval text is at least the threshold. Every removal is recorded with its reason and the
eval id it matched, for the provenance log.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from s15.normalize import jaccard, text_for_dedup, word_ngrams

THRESHOLD = 0.8


@dataclass(frozen=True)
class Removal:
    train_id: str
    reason: str  # "exact" or "near_duplicate"
    eval_id: str
    similarity: float


def contamination(
    train: Sequence[tuple[str, str]], evals: Sequence[tuple[str, str]], threshold: float = THRESHOLD
) -> list[Removal]:
    """Train rows (id, text) that must be removed because of eval rows (id, text)."""
    exact: dict[str, str] = {}
    grams: list[tuple[str, frozenset[tuple[str, ...]]]] = []
    index: dict[tuple[str, ...], set[int]] = defaultdict(set)
    for eid, text in evals:
        exact.setdefault(text_for_dedup(text), eid)
        g = word_ngrams(text)
        grams.append((eid, g))
        for gram in g:
            index[gram].add(len(grams) - 1)
    removals: list[Removal] = []
    for tid, text in train:
        norm = text_for_dedup(text)
        if norm in exact:
            removals.append(Removal(tid, "exact", exact[norm], 1.0))
            continue
        g = word_ngrams(text)
        candidates: set[int] = set()
        for gram in g:
            candidates |= index.get(gram, set())
        best: tuple[float, str] | None = None
        for i in candidates:
            sim = jaccard(g, grams[i][1])
            if sim >= threshold and (best is None or sim > best[0]):
                best = (sim, grams[i][0])
        if best is not None:
            removals.append(Removal(tid, "near_duplicate", best[1], round(best[0], 4)))
    return removals


def assert_clean(train_texts: Sequence[str], eval_texts: Sequence[str], threshold: float = THRESHOLD) -> None:
    """Guard used by the training-file writer: raises if any train text is an eval text or a near-duplicate."""
    found = contamination(list(enumerate_ids(train_texts, "t")), list(enumerate_ids(eval_texts, "e")), threshold)
    if found:
        first = found[0]
        raise ValueError(f"contamination: {len(found)} training rows match eval rows (first: {first.reason})")


def enumerate_ids(texts: Sequence[str], prefix: str) -> list[tuple[str, str]]:
    return [(f"{prefix}{i}", t) for i, t in enumerate(texts)]
