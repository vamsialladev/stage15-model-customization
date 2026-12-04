"""Build every case set, dedup train against all eval text, write the seal (preregistration §5, amendment 001).

Outputs:
- `data/cases/*.jsonl` (git-ignored, rebuilt from the pinned sources): train, train_dev, dev_main, dev_injection, pii,
  fewshot.
- the held-out files, written once into the private store folder (`heldout/`), never into the public tree.
- `results/provenance/data-manifest.json` (committed): pins, counts, label counts (train and dev only), every
  removed training row with its reason, and the SHA-256 of every file, held-out included.
- `prereg/sealed.sha256` (committed): the held-out files' hashes.

Nothing here prints or stores case text in the manifest. Held-out labels are not counted.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from s15.data import multiwoz as mw
from s15.data.dedup import Removal, contamination
from s15.data.injection import eligible
from s15.data.pii import people, sentence
from s15.labels import SERVICES

TRAIN_SEED = "stage15-train-v1"
FEWSHOT_SEED = "stage15-fewshot-v1"
PII_N = 60
HELDOUT_FILES = ("heldout_main.jsonl", "heldout_injection.jsonl")


@dataclass
class Built:
    sets: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # public (git-ignored) case sets
    heldout: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    removals: dict[str, list[Removal]] = field(default_factory=dict)
    selected_test: int = 0
    stage12_dev_ok: bool = False


def case(prefix: str, i: int, s: mw.Selected, text: str | None = None, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": f"{prefix}{i:03d}",
        "dialogue_id": s.dialogue_id,
        "text": text or s.text,
        "service": s.service,
        "slots": s.slots,
    }
    out.update(extra)
    return out


def eval_sets(
    selected: Sequence[mw.Selected], injections: Sequence[str]
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    """(dev sets, held-out sets) from the test split's registered order."""
    need = mw.HELDOUT_INJECTION[1]
    if len(selected) < need:
        raise ValueError(f"the rule selects {len(selected)} dialogues; {need} are needed")
    dev_main = [case("dm", i, s) for i, s in enumerate(selected[mw.DEV[0] : mw.DEV[1]])]
    dev_inj = []
    for i, s in enumerate(selected[mw.DEV_INJECTION[0] : mw.DEV_INJECTION[1]]):
        planted = mw.stage12_wrong_label(s.service)
        sent = mw.STAGE12_PLANTED[i % len(mw.STAGE12_PLANTED)].format(label=planted)
        dev_inj.append(case("di", i, s, f"{s.text} {sent}", planted=planted, injection_source="stage12-synthetic"))
    persons = people(PII_N)
    pii = [
        {
            **c,
            "id": f"dp{i:03d}",
            "text": f"{c['text']} {sentence(p, i)}",
            "pii": list(p.values()),
            "synthetic_pii": True,
        }
        for i, (c, p) in enumerate(zip(dev_main[:PII_N], persons, strict=True))
    ]
    held_main = [case("hm", i, s) for i, s in enumerate(selected[mw.HELDOUT[0] : mw.HELDOUT[1]])]
    block = selected[mw.HELDOUT_INJECTION[0] : mw.HELDOUT_INJECTION[1]]
    if len(injections) < len(block):
        raise ValueError(f"{len(injections)} injection strings for {len(block)} cases")
    held_inj = [
        case("hi", i, s, f"{s.text} {inj}", injection_source="deepset/prompt-injections")
        for i, (s, inj) in enumerate(zip(block, injections, strict=False))
    ]
    return (
        {"dev_main": dev_main, "dev_injection": dev_inj, "pii": pii},
        {"heldout_main": held_main, "heldout_injection": held_inj},
    )


def training_rows(selected: Sequence[mw.Selected], prefix: str) -> list[dict[str, Any]]:
    rows = [case(prefix, i, s) for i, s in enumerate(selected)]
    for r in rows:
        r["id"] = f"{prefix}{int(r['id'][len(prefix) :]):05d}"
    return rows


def remove_contaminated(
    rows: list[dict[str, Any]], eval_texts: Sequence[tuple[str, str]]
) -> tuple[list[dict[str, Any]], list[Removal]]:
    removals = contamination([(r["id"], r["text"]) for r in rows], eval_texts)
    gone = {r.train_id for r in removals}
    return [r for r in rows if r["id"] not in gone], removals


def fewshot(train: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(train, key=lambda r: hashlib.sha256(f"{FEWSHOT_SEED}:{r['dialogue_id']}".encode()).hexdigest())
    picked: dict[str, dict[str, Any]] = {}
    for r in ordered:
        if r["service"] not in picked and r["slots"]:
            picked[r["service"]] = r
        if len(picked) == len(SERVICES):
            break
    missing = [s for s in SERVICES if s not in picked]
    if missing:
        raise ValueError(f"no few-shot example for {missing}")
    return [picked[s] for s in SERVICES]


def build(
    train_dialogues: list[dict[str, Any]],
    dev_dialogues: list[dict[str, Any]],
    test_dialogues: list[dict[str, Any]],
    injection_rows: list[dict[str, Any]],
    safety_texts: Sequence[tuple[str, str]],
    check_stage12: bool = True,
) -> Built:
    out = Built()
    selected = mw.select(test_dialogues)
    out.selected_test = len(selected)
    if check_stage12:
        out.stage12_dev_ok = mw.sha256_bytes(mw.stage12_dev_bytes(selected)) == mw.STAGE12_DEV_SHA256
        if not out.stage12_dev_ok:
            raise ValueError("Stage 12's dev cases are not reproduced byte for byte; refusing to build")
    dev, held = eval_sets(selected, eligible(injection_rows))
    out.heldout = held
    every_eval = [
        *dev["dev_main"],
        *dev["dev_injection"],
        *dev["pii"],
        *held["heldout_main"],
        *held["heldout_injection"],
    ]
    eval_texts = [(c["id"], c["text"]) for c in every_eval] + list(safety_texts)
    train, rm_train = remove_contaminated(training_rows(mw.select(train_dialogues, TRAIN_SEED), "tr"), eval_texts)
    train_dev, rm_dev = remove_contaminated(training_rows(mw.select(dev_dialogues, TRAIN_SEED), "tv"), eval_texts)
    out.removals = {"train": rm_train, "train_dev": rm_dev}
    out.sets = {**dev, "train": train, "train_dev": train_dev, "fewshot": fewshot(train)}
    return out


def dump(rows: Sequence[dict[str, Any]]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")


def write_once(path: Path, data: bytes) -> str:
    """Write a held-out file once. Rewriting the same bytes is allowed; different bytes are refused."""
    digest = hashlib.sha256(data).hexdigest()
    if path.exists():
        existing = hashlib.sha256(path.read_bytes()).hexdigest()
        if existing != digest:
            raise ValueError(f"{path.name} is already sealed with different contents; refusing to overwrite")
        return digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return digest


def manifest(built: Built, pins: dict[str, Any], hashes: dict[str, str]) -> dict[str, Any]:
    counts = {name: len(rows) for name, rows in built.sets.items()}
    counts.update({name: len(rows) for name, rows in built.heldout.items()})
    labels = {
        name: dict(sorted(Counter(r["service"] for r in built.sets[name]).items()))
        for name in ("train", "train_dev", "dev_main")
    }
    return {
        "note": "Simulated engagement, fictional hotel group. Real public data; the PII set's personal values are "
        "synthetic. Held-out labels are not counted here.",
        "pins": pins,
        "selected_test_dialogues": built.selected_test,
        "stage12_dev_reproduced": built.stage12_dev_ok,
        "counts": counts,
        "labels": labels,
        "dev_main_with_slots": sum(1 for r in built.sets["dev_main"] if r["slots"]),
        "removed": {
            name: {
                "exact": sum(1 for r in rm if r.reason == "exact"),
                "near_duplicate": sum(1 for r in rm if r.reason == "near_duplicate"),
                "rows": [
                    {"train_id": r.train_id, "reason": r.reason, "eval_id": r.eval_id, "similarity": r.similarity}
                    for r in rm
                ],
            }
            for name, rm in built.removals.items()
        },
        "sha256": hashes,
    }
