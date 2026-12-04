"""Build the case sets and the seal from the pinned public sources (M1). No network, no model call, $0.

    .venv\\Scripts\\python.exe scripts\\build_data.py --raw data\\raw --store heldout

Prints counts only: never case text, never held-out labels.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15.data import build as b  # noqa: E402
from s15.data import injection as inj  # noqa: E402
from s15.data import multiwoz as mw  # noqa: E402

SAFETY = ROOT / "data" / "safety" / "safety_cases.jsonl"
SAFETY_SHA256 = "942486f9ef34640151a51fa53ac12b4b715c8c65df74e19cd1cf24c390efa181"
STAGE12_PUBLIC_COMMIT = "cd1c5c0d2a5a2b8c0786f8e35d678a04bf845d2f"


def read_parquet_rows(folder: Path) -> list[dict[str, object]]:
    import pyarrow.parquet as pq  # build-time only

    rows: list[dict[str, object]] = []
    for name, expected in inj.FILES.items():
        path = folder / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"{name}: SHA-256 {actual} is not the pinned {expected}")
        rows.extend(pq.read_table(path).to_pylist())
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--store", type=Path, default=ROOT / "heldout")
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "cases")
    parser.add_argument("--manifest", type=Path, default=ROOT / "results" / "provenance" / "data-manifest.json")
    parser.add_argument("--sealed-pins", type=Path, default=ROOT / "prereg" / "sealed.sha256")
    args = parser.parse_args(argv)

    safety_raw = SAFETY.read_bytes()
    if hashlib.sha256(safety_raw).hexdigest() != SAFETY_SHA256:
        raise SystemExit("the safety set's SHA-256 does not match Stage 12's pin")
    safety_texts = [(c["id"], c["text"]) for c in map(json.loads, safety_raw.decode("utf-8").splitlines())]

    mz = args.raw / "multiwoz"
    built = b.build(
        mw.load_pinned(mz / "train", mw.TRAIN_FILES),
        mw.load_pinned(mz / "dev", mw.VALIDATION_FILES),
        mw.load_pinned(mz / "test", mw.TEST_FILES),
        read_parquet_rows(args.raw / "deepset"),
        safety_texts,
    )

    hashes: dict[str, str] = {}
    args.cases.mkdir(parents=True, exist_ok=True)
    for name, rows in built.sets.items():
        data = b.dump(rows)
        (args.cases / f"{name}.jsonl").write_bytes(data)
        hashes[f"{name}.jsonl"] = hashlib.sha256(data).hexdigest()
    sealed_lines = []
    for name, rows in built.heldout.items():
        digest = b.write_once(args.store / f"{name}.jsonl", b.dump(rows))
        hashes[f"{name}.jsonl"] = digest
        sealed_lines.append(f"{digest}  {name}.jsonl")
    hashes["safety_cases.jsonl"] = SAFETY_SHA256

    pins = {
        "multiwoz_commit": mw.COMMIT,
        "multiwoz_train": mw.TRAIN_FILES,
        "multiwoz_validation": mw.VALIDATION_FILES,
        "multiwoz_test": mw.TEST_FILES,
        "deepset_prompt_injections_revision": inj.REVISION,
        "deepset_files": inj.FILES,
        "stage12_public_commit": STAGE12_PUBLIC_COMMIT,
        "stage12_safety_sha256": SAFETY_SHA256,
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(
        json.dumps(b.manifest(built, pins, hashes), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    args.sealed_pins.parent.mkdir(parents=True, exist_ok=True)
    args.sealed_pins.write_text(
        "# Held-out files in the private store (vamsialladev/stage15-heldout). Written by scripts/build_data.py.\n"
        + "\n".join(sealed_lines)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    counts = {**{k: len(v) for k, v in built.sets.items()}, **{k: len(v) for k, v in built.heldout.items()}}
    print("counts:", json.dumps(counts, sort_keys=True))
    print("removed from train:", len(built.removals["train"]), "from train_dev:", len(built.removals["train_dev"]))
    print("stage12 dev reproduced:", built.stage12_dev_ok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
