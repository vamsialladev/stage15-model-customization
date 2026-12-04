"""Load case sets and few-shot examples the same way everywhere (laptop runs and the GPU pod)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from s15 import prompts

# where each set lives, relative to the cases folder / the store / the repo
CASE_FILES = {
    "dev_main": "dev_main.jsonl",
    "dev_injection": "dev_injection.jsonl",
    "pii": "pii.jsonl",
    "train": "train.jsonl",
    "train_dev": "train_dev.jsonl",
    "fewshot": "fewshot.jsonl",
}
STORE_FILES = {"heldout_main": "heldout_main.jsonl", "heldout_injection": "heldout_injection.jsonl"}
SAFETY_FILE = "data/safety/safety_cases.jsonl"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def examples(rows: Sequence[dict[str, Any]]) -> list[prompts.Example]:
    """Few-shot rows -> examples whose answers use the first annotated alternative, as in training."""
    return [
        prompts.Example(r["text"], r["service"], {k: prompts.first_value(v) for k, v in r["slots"].items()})
        for r in rows
    ]


def load(case_set: str, cases: Path, store: Path, repo: Path) -> list[dict[str, Any]]:
    if case_set in CASE_FILES:
        return read_jsonl(cases / CASE_FILES[case_set])
    if case_set in STORE_FILES:
        return read_jsonl(store / STORE_FILES[case_set])
    if case_set == "safety":
        return read_jsonl(repo / SAFETY_FILE)
    raise ValueError(f"unknown case set {case_set!r}")
