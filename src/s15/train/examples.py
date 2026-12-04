"""Training examples: the arm's own zero-shot prompt plus the canonical answer (preregistration §4). No torch.

C is trained on exactly the messages it will see at inference (system instructions + the guest message), with the
answer rendered canonically from the first annotated alternative. Loss is on the answer tokens only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from s15 import prompts
from s15.contract import render_service_answer
from s15.data.dedup import assert_clean


@dataclass(frozen=True)
class ChatExample:
    id: str
    prompt_messages: list[dict[str, str]]
    answer: str


def to_example(row: Mapping[str, Any]) -> ChatExample:
    slots = {k: prompts.first_value(v) for k, v in row["slots"].items()}
    return ChatExample(row["id"], prompts.main_messages(row["text"]), render_service_answer(row["service"], slots))


def build(rows: Iterable[Mapping[str, Any]], eval_texts: Sequence[str]) -> list[ChatExample]:
    """Examples for training. Refuses if any training text is an eval text or a near-duplicate of one."""
    rows = list(rows)
    assert_clean([r["text"] for r in rows], eval_texts)
    return [to_example(r) for r in rows]
