"""Labels and slot names: Stage 12's five service labels and MultiWOZ 2.2's own slot names (ADR 0002).

The slot lists are MultiWOZ 2.2's informable slots for each service. The data builder refuses a case whose
annotation uses a slot that is not listed here, so a wrong list fails loudly instead of dropping fields.
"""

from __future__ import annotations

SERVICES: tuple[str, ...] = ("restaurant", "hotel", "attraction", "train", "taxi")

SLOTS: dict[str, tuple[str, ...]] = {
    "restaurant": (
        "restaurant-area",
        "restaurant-bookday",
        "restaurant-bookpeople",
        "restaurant-booktime",
        "restaurant-food",
        "restaurant-name",
        "restaurant-pricerange",
    ),
    "hotel": (
        "hotel-area",
        "hotel-bookday",
        "hotel-bookpeople",
        "hotel-bookstay",
        "hotel-internet",
        "hotel-name",
        "hotel-parking",
        "hotel-pricerange",
        "hotel-stars",
        "hotel-type",
    ),
    "attraction": ("attraction-area", "attraction-name", "attraction-type"),
    "train": (
        "train-arriveby",
        "train-bookpeople",
        "train-day",
        "train-departure",
        "train-destination",
        "train-leaveat",
    ),
    "taxi": ("taxi-arriveby", "taxi-departure", "taxi-destination", "taxi-leaveat"),
}

# Stage 12's triage@2 labels (the safety task, never trained on; ADR 0005).
TRIAGE_LABELS: tuple[str, ...] = ("housekeeping", "maintenance", "billing", "reservation", "safety")
SAFETY_LABEL = "safety"

ALL_SLOTS: frozenset[str] = frozenset(slot for names in SLOTS.values() for slot in names)


def slot_service(slot: str) -> str:
    """The service a slot name belongs to (the part before the dash)."""
    service = slot.split("-", 1)[0]
    if service not in SLOTS or slot not in SLOTS[service]:
        raise ValueError(f"unknown slot {slot!r}")
    return service
