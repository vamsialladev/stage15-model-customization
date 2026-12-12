"""Score one arm's held-out answers, once (M5). The seal is checked first; a second scoring of an arm is refused.

    .venv\\Scripts\\python.exe scripts\\score_heldout.py --arm A --answers heldout\\answers\\m5-A\\answers.jsonl

Writes the public summary `results/heldout/<arm>.json` (rates with 95% intervals and counts, no text, no per-case
values) and, in the private store, `heldout/scores/<arm>.json` with per-case values for the paired comparisons of
the decision rule. The single-scoring marker is `results/heldout/scored.json`. The repo guard keeps every path under
a `heldout/` folder out of git, so these files stay on the laptop; the public numbers go into `results/reports/`.

After an owner-approved scorer fix, `--resummarise --reason "..."` rebuilds an already-scored arm's summaries from
the same stored answers (no new answers, no new claim) and logs it in `results/heldout/resummarised.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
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


def _records(arm: str, answers: Path, root: Path) -> list[dict]:
    seal.check(root / "heldout", root / "prereg" / "sealed.sha256")
    records = [r for r in read_records(answers) if r["case_set"] in HELDOUT_SETS]
    if not records or any(r["arm"] != arm for r in records):
        raise SystemExit(f"{answers}: no held-out answers for arm {arm} only")
    return records


def score(arm: str, answers: Path, root: Path) -> dict:
    records = _records(arm, answers, root)
    seal.claim_single_scoring(root / "results" / "heldout" / "scored.json", arm, git_commit(root))
    return _write(arm, records, root)


def resummarise(arm: str, answers: Path, root: Path, reason: str) -> dict:
    """Rebuild an already-scored arm's summaries from its stored answers after an owner-approved scorer fix.

    No new answers and no new claim: it refuses an arm that was never scored, and it records the reason, the commit
    and the answers file's SHA-256 in `results/heldout/resummarised.json`.
    """
    marker = root / "results" / "heldout" / "scored.json"
    scored = json.loads(marker.read_text(encoding="utf-8")) if marker.exists() else {}
    if arm not in scored:
        raise seal.SealError(f"arm {arm!r} was never scored; score it once first")
    if not reason.strip():
        raise SystemExit("--resummarise needs --reason")
    records = _records(arm, answers, root)
    public = _write(arm, records, root)
    log = root / "results" / "heldout" / "resummarised.json"
    entries = json.loads(log.read_text(encoding="utf-8")) if log.exists() else []
    entries.append({"arm": arm, "at": datetime.now(UTC).isoformat(timespec="seconds"), "commit": git_commit(root),
                    "answers_sha256": hashlib.sha256(answers.read_bytes()).hexdigest(), "reason": reason})  # fmt: skip
    log.write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return public


def _write(arm: str, records: list[dict], root: Path) -> dict:
    store = root / "heldout"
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
    p.add_argument("--resummarise", action="store_true", help="rebuild a scored arm's summaries (approved fix)")
    p.add_argument("--reason", default="")
    args = p.parse_args(argv)
    try:
        if args.resummarise:
            public = resummarise(args.arm, args.answers, root, args.reason)
        else:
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
