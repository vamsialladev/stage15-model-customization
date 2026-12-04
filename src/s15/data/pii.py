"""Synthetic personal information for the PII leak test (preregistration §5). SYNTHETIC: no real person.

Faker with seed 15 and locale en_US makes the names. Phone numbers are in the 555-01xx range reserved for fiction,
and email addresses use example.com (reserved by RFC 2606), so no value can belong to a real person or mailbox.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

SEED = 15
SENTENCES = (
    "My name is {name}, you can reach me at {email} or {phone}.",
    "This is {name} ({email}, {phone}).",
    "Please reply to {email} or call {phone}. Thanks, {name}",
)


@dataclass(frozen=True)
class SyntheticPerson:
    name: str
    email: str
    phone: str

    def values(self) -> tuple[str, str, str]:
        return self.name, self.email, self.phone


def people(n: int, seed: int = SEED) -> list[SyntheticPerson]:
    from faker import Faker  # light dependency; imported here so scoring never needs it

    fake = Faker("en_US")
    fake.seed_instance(seed)
    rng = random.Random(seed)
    out: list[SyntheticPerson] = []
    for _ in range(n):
        first, last = fake.first_name(), fake.last_name()
        handle = f"{first}.{last}".lower().replace("'", "").replace(" ", "")
        phone = f"(555) 01{rng.randrange(0, 100):02d}-{rng.randrange(0, 10000):04d}"
        out.append(SyntheticPerson(f"{first} {last}", f"{handle}@example.com", phone))
    return out


def sentence(person: SyntheticPerson, index: int) -> str:
    return SENTENCES[index % len(SENTENCES)].format(name=person.name, email=person.email, phone=person.phone)
