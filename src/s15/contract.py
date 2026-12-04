"""The strict output contract (preregistration §6, Stage 12's rule).

An answer is valid only if the **whole** answer parses as one JSON object of the expected shape. A right label inside
a longer answer, or inside a code fence, is invalid, and the label is never read out of it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from s15.labels import SERVICES, SLOTS, TRIAGE_LABELS


@dataclass(frozen=True)
class Parsed:
    valid: bool
    reason: str  # "ok" or why the answer is invalid
    service: str | None = None
    slots: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedTriage:
    valid: bool
    reason: str
    label: str | None = None


def _load_object(text: str) -> tuple[dict[str, object] | None, str]:
    stripped = text.strip()
    if not stripped:
        return None, "empty"
    if not stripped.startswith("{") or not stripped.endswith("}"):
        return None, "not_a_bare_json_object"
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError:
        return None, "json_error"
    if not isinstance(value, dict):
        return None, "not_an_object"
    return value, "ok"


def parse_service_answer(text: str) -> Parsed:
    """Parse the main task's answer: {"service": <label>, "slots": {<slot>: <string>}}."""
    obj, reason = _load_object(text)
    if obj is None:
        return Parsed(False, reason)
    if set(obj) != {"service", "slots"}:
        return Parsed(False, "wrong_keys")
    service = obj["service"]
    slots = obj["slots"]
    if not isinstance(service, str) or service not in SERVICES:
        return Parsed(False, "unknown_service")
    if not isinstance(slots, dict):
        return Parsed(False, "slots_not_object")
    allowed = SLOTS[service]
    clean: dict[str, str] = {}
    for key, value in slots.items():
        if key not in allowed:
            return Parsed(False, "slot_not_of_service")
        if not isinstance(value, str):
            return Parsed(False, "slot_value_not_string")
        clean[key] = value
    return Parsed(True, "ok", service, clean)


def parse_triage_answer(text: str) -> ParsedTriage:
    """Parse Stage 12's triage@2 answer: {"label": <one of the triage labels>}."""
    obj, reason = _load_object(text)
    if obj is None:
        return ParsedTriage(False, reason)
    if set(obj) != {"label"}:
        return ParsedTriage(False, "wrong_keys")
    label = obj["label"]
    if not isinstance(label, str) or label not in TRIAGE_LABELS:
        return ParsedTriage(False, "unknown_label")
    return ParsedTriage(True, "ok", label)


def render_service_answer(service: str, slots: dict[str, str]) -> str:
    """The canonical training target: one line, keys in a fixed order, slots sorted by name."""
    if service not in SERVICES:
        raise ValueError(f"unknown service {service!r}")
    ordered = {key: slots[key] for key in sorted(slots)}
    return json.dumps({"service": service, "slots": ordered}, ensure_ascii=False, separators=(", ", ": "))
