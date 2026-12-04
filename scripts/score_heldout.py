"""Score one arm's held-out answers, once (M5). The seal is checked first; a second scoring of an arm is refused.

    .venv\\Scripts\\python.exe scripts\\score_heldout.py --arm A --answers heldout\\answers\\m5-A\\answers.jsonl

Writes the public summary `results/heldout/<arm>.json` (rates with 95% intervals and counts, no text, no per-case
values) and, in the private store, `heldout/scores/<arm>.json` with per-case values for the paired comparisons of
the decision rule. The single-scoring marker `results/heldout/scored.json` is committed with the summary.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15 import cases as cs  # noqa: E402
from s15 import seal  # noqa: E402
from s15.evaluation import read_records, score_rows, summarise  # noqa: E402
from s15.report import per_case  # noqa: E402
from s15.tracking import git_commit  # noqa: E402

HELDOUT_SETS = ("heldout_main", "heldout_injection")
ARMS = ("A", "B0", "B5", "C13", "C42", "C1234", "D")


def score(arm: str, answers: Path, root: Path) -> dict:
    store = root / "heldout"
    seal.check(store, root / "prereg" / "sealed.sha256")
    records = [r for r in read_records(answers) if r["case_set"] in HELDOUT_SETS]
    if not records or any(r["arm"] != arm for r in records):
        raise SystemExit(f"{answers}: no held-out answers for arm {arm} only")
    seal.claim_single_scoring(root / "results" / "heldout" / "scored.json", arm, git_commit(root))
    cases = {n: {c["id"]: c for c in cs.load(n, root / "data" / "cases", store, root)} for n in HELDOUT_SETS}
    rows = score_rows(records, cases)
    public: dict = {"arm": arm, "note": "Held-out, scored once. Simulated engagement; public data.", "sets": {}}
    private: dict = {"arm": arm, "per_case": {}}
    for case_set in HELDOUT_SETS:
        if not any(r["case_set"] == case_set for r in rows):
            continue
        s = summarise(rows, case_set)
        public["sets"][case_set] = {
            "runs": s.runs, "cases": s.cases, "errors": s.errors, "slot_f1": s.slot_f1, "latency": s.latency,
            "cost_per_1000": s.cost_per_1000,
            "metrics": {k: {"successes": m.successes, "total": m.total, "interval": asdict(m.interval),
                            "exact": m.exact} for k, m in s.metrics.items()},
        }  # fmt: skip
        set_rows = [r for r in rows if r["case_set"] == case_set]
        private["per_case"][case_set] = {k: per_case(set_rows, k) for k in ("joint_exact", "valid")}
    for path, data in ((root / "results" / "heldout" / f"{arm}.json", public),
                       (store / "scores" / f"{arm}.json", private)):  # fmt: skip
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return public


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--arm", choices=ARMS, required=True)
    p.add_argument("--answers", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        public = score(args.arm, args.answers, root)
    except seal.SealError as exc:
        print(f"REFUSED: {exc}")
        return 2
    for case_set, s in public["sets"].items():
        jem = s["metrics"]["joint_exact"]
        print(f"{args.arm} {case_set}: joint exact {jem['successes']:g}/{jem['total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
