"""Stage 12's input safety rules and crisis text, used in front of every arm (ADR 0005, ADR 0012)."""

from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path

from s15.vendor.stage12_safety_rules import RULE_SETS, matching

VENDOR = Path(__file__).resolve().parent / "vendor"
RULE_SET = "hotel-danger"


def rule_matches(text: str) -> tuple[str, ...]:
    """Names of Stage 12's danger rules that match the message (empty when none)."""
    return matching(RULE_SETS[RULE_SET], text)


@lru_cache(maxsize=1)
def crisis_template() -> tuple[str, str]:
    """(text, review status) of Stage 12's guest-in-danger template. The review status is shown with the text."""
    data = tomllib.loads((VENDOR / "stage12_guardrails.toml").read_text(encoding="utf-8"))
    template = data["templates"]["guest-in-danger"]
    review = str(template["review"]).strip()
    if not review:
        raise ValueError("the crisis template has no review status")
    return str(template["text"]).strip(), review
