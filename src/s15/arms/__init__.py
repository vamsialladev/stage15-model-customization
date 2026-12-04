"""Model adapters. Every arm answers chat messages and reports tokens, latency and finish reason."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    finish_reason: str
    error: str = ""  # an error kind when the call failed; text is then empty


class Arm(Protocol):
    name: str
    model: str
    provider: str

    def complete(self, messages: list[dict[str, str]], max_tokens: int) -> Completion: ...

    def worst_case_usd(self, messages: list[dict[str, str]], max_tokens: int) -> float: ...
