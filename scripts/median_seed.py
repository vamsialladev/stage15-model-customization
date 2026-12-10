"""Arm D's seed, on the laptop: score C's dev runs with the repo's scorer and take the median seed (registration).

    .venv\\Scripts\\python.exe scripts\\median_seed.py results\\pod\\m4s3r2\\runs\\m4s3-C13 ^
        results\\pod\\m4s3r2\\runs\\m4s3-C42 results\\pod\\m4s3r2\\runs\\m4s3-C1234 --out results\\m4\\median_seed.json

Each run folder holds one C seed's dev answers. The scorer reads the raw answers (not the pod's own counts), takes
dev_main joint exact match, and `steps.median_seed` picks the seed (ties to the lower seed). The pod reads the
record in session `m4s3d` and in M5 (owner decision N).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15 import cases as cs  # noqa: E402
from s15.evaluation import read_records, score_rows, summarise  # noqa: E402
from s15.pod import steps as st  # noqa: E402


def dev_joint_exact(run_dir: Path, root: Path) -> tuple[int, int, int]:
    """(seed, successes, total) of dev_main joint exact match for one C run, scored from its raw answers."""
    records = [r for r in read_records(run_dir / "answers.jsonl") if r["case_set"] == "dev_main"]
    if not records:
        raise SystemExit(f"{run_dir}: no dev_main answers")
    arms = {r["arm"] for r in records}
    if len(arms) != 1 or not next(iter(arms)).startswith("C"):
        raise SystemExit(f"{run_dir}: expected one C arm, found {sorted(arms)}")
    seed = int(next(iter(arms))[1:])
    cases = {"dev_main": {c["id"]: c for c in cs.load("dev_main", root / "data" / "cases", root / "heldout", root)}}
    m = summarise(score_rows(records, cases), "dev_main").metrics["joint_exact"]
    return seed, int(m.successes), m.total


def record(run_dirs: list[Path], root: Path) -> dict[str, Any]:
    scores: dict[int, dict[str, Any]] = {}
    for d in run_dirs:
        seed, ok, total = dev_joint_exact(d, root)
        if seed in scores:
            raise SystemExit(f"seed {seed} appears twice")
        scores[seed] = {"joint_exact": ok, "n": total, "run": d.as_posix()}
    seed = st.median_seed({s: v["joint_exact"] / v["n"] for s, v in scores.items()})
    return {"seed": seed, "rule": "median of C's seeds on dev_main joint exact match; ties to the lower seed",
            "dev_main": {f"C{s}": scores[s] for s in sorted(scores)}}  # fmt: skip


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    rec = record(args.runs, root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    scores = ", ".join(f"{k} {v['joint_exact']}/{v['n']}" for k, v in rec["dev_main"].items())
    print(f"median seed C{rec['seed']}: {scores}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
