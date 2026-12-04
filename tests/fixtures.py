"""Small MultiWOZ-2.2-shaped dialogues for tests. Invented text: never reported, never trained on."""

from __future__ import annotations

from typing import Any

from s15.labels import SERVICES, SLOTS

WORDS = (
    "blue",
    "quiet",
    "early",
    "late",
    "small",
    "grand",
    "river",
    "market",
    "garden",
    "harbour",
    "station",
    "bridge",
    "museum",
    "park",
    "corner",
    "square",
    "tower",
    "valley",
    "meadow",
    "forest",
)


def dialogue(
    did: str,
    service: str,
    text: str,
    slots: dict[str, list[str]] | None = None,
    extra_active: str | None = None,
    speaker: str = "USER",
) -> dict[str, Any]:
    frames = [{"service": service, "state": {"active_intent": f"find_{service}", "slot_values": slots or {}}}]
    if extra_active:
        frames.append({"service": extra_active, "state": {"active_intent": f"find_{extra_active}", "slot_values": {}}})
    frames.append({"service": "police", "state": {"active_intent": "NONE", "slot_values": {}}})
    return {"dialogue_id": did, "turns": [{"turn_id": "0", "speaker": speaker, "utterance": text, "frames": frames}]}


def unique_text(i: int, prefix: str) -> str:
    """Distinct texts with little word overlap, so near-duplicate checks do not fire by accident."""
    a, b, c = WORDS[i % 20], WORDS[(i // 20) % 20], WORDS[(i // 400) % 20]
    return f"{prefix} {i} {a} {b} {c} request number {i * 7 + 3}"


def many(n: int, prefix: str, start: int = 0) -> list[dict[str, Any]]:
    out = []
    for i in range(start, start + n):
        service = SERVICES[i % len(SERVICES)]
        slot = SLOTS[service][0]
        out.append(dialogue(f"{prefix.upper()}{i:05d}.json", service, unique_text(i, prefix), {slot: [f"v{i}"]}))
    return out
