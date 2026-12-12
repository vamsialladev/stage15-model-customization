"""Stored results for the Stage 15 results explorer (`explorer/streamlit_app.py`). Reads committed files only.

Every figure in `explorer/figures.toml` quotes its source word for word: a committed report, the README or the
verification log. `problems()` proves that every number a figure shows is in its quote and that every PASS or FAIL is
the one its source states (the explorer never judges a rule line itself; the frozen driver did, once). Nothing here
calls a model, reads a key, opens a network connection or writes a file.

Simulated client engagement for a fictional hotel group; public data plus synthetic personal information.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "explorer" / "figures.toml"
PARTS = {
    "R": "Decision rule",
    "H": "Held-out results",
    "I": "Injection",
    "K": "Cost",
    "V": "Dev results",
    "S": "Spend",
}
# PASS and FAIL must be written in the quote itself: they are the registered rule's outcome, stated by its report.
STATED = ("PASS", "FAIL")
VERDICTS = (*STATED, "DECISION", "REPORTED", "PROJECTED", "CODE BUG")
# Sources a figure may never cite: the private held-out store (cases, answers, per-case scores), secrets.
FORBIDDEN = re.compile(r"(^|/)heldout/|(^|/)sealed/|(^|/)\.env|secrets", re.I)

# A number on screen; digits inside names are not results (B5, C13, Q4_K_M, c7i, L4).
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\dx×])%?")


@dataclass(frozen=True)
class Figure:
    id: str
    part: str
    section: str
    label: str
    value: str
    verdict: str
    source: str
    quote: str
    note: str = ""


def load(path: Path = FIGURES) -> list[Figure]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [Figure(**entry) for entry in data["figure"]]


def tokens(text: str) -> set[str]:
    """The numbers in a text as written, without commas or a percent sign: "1,575.02" and "96.7%" give 1575.02, 96.7."""
    return {token.rstrip("%").replace(",", "") for token in NUMBER.findall(text)}


@cache
def text_of(source: str) -> str:
    return (ROOT / source).read_text(encoding="utf-8")


def problems(figures: list[Figure]) -> list[str]:
    """Everything wrong with the figures; an empty list means every figure traces to its source."""
    found: list[str] = []
    seen: set[str] = set()
    for f in figures:
        at = f"{f.id}:"
        if f.id in seen:
            found.append(f"{at} duplicate id")
        seen.add(f.id)
        if f.part not in PARTS:
            found.append(f"{at} unknown part {f.part!r}")
        if f.verdict not in VERDICTS:
            found.append(f"{at} unknown verdict {f.verdict!r}")
        if FORBIDDEN.search(f.source.replace("\\", "/")) or not (ROOT / f.source).is_file():
            found.append(f"{at} source {f.source!r} is missing or may not be cited")
            continue
        if not f.quote or f.quote not in text_of(f.source):
            found.append(f"{at} quote not found in {f.source}")
            continue
        stray = (tokens(f.value) | tokens(f.label) | tokens(f.note)) - tokens(f.quote)
        if stray:
            found.append(f"{at} numbers not in its quote: {sorted(stray)}")
        if f.verdict in STATED and f.verdict not in f.quote:
            found.append(f"{at} says {f.verdict} but its quote does not")
    return found


def by_part(figures: list[Figure], part: str) -> dict[str, list[Figure]]:
    """One part's figures by section, in file order."""
    out: dict[str, list[Figure]] = {}
    for f in figures:
        if f.part == part:
            out.setdefault(f.section, []).append(f)
    return out


def by_id(figures: list[Figure]) -> dict[str, Figure]:
    return {f.id: f for f in figures}


def line_of(source: str, quote: str) -> str:
    """The numbered line of a file that holds the start of a quote."""
    first = quote.splitlines()[0] if quote else ""
    for number, line in enumerate(text_of(source).splitlines(), start=1):
        if first and first in line:
            return f"line {number}: {line.strip()}"
    return ""


def search(figures: list[Figure], text: str, parts: list[str]) -> list[Figure]:
    words = text.lower().split()
    out = []
    for f in figures:
        if parts and f.part not in parts:
            continue
        haystack = " ".join([f.id, f.section, f.label, f.value, f.verdict, f.source]).lower()
        if all(word in haystack for word in words):
            out.append(f)
    return out
