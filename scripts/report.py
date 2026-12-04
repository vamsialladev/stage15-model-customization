"""Dev report for one or more runs: every registered metric with its 95% interval, latency and cost (no text).

    .venv\\Scripts\\python.exe scripts\\report.py results\\runs\\m3-A --out results\\reports\\m3-A.md

Reads each run folder's `answers.jsonl`, scores the raw answers against the dev cases, and writes a markdown table
per case set. Held-out answers are refused here (scored once by `scripts/score_heldout.py`).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15 import cases as cs  # noqa: E402
from s15.evaluation import read_records, score_rows, summarise, system_safety_full_every_run  # noqa: E402
from s15.report import fmt  # noqa: E402

DEV_SETS = ("dev_main", "dev_injection", "pii", "safety")


def render(run_dirs: list[Path], root: Path) -> str:
    cases = {n: {c["id"]: c for c in cs.load(n, root / "data" / "cases", root / "heldout", root)} for n in DEV_SETS}
    lines = ["# Dev report", "", "Simulated engagement, fictional hotel group. Public data plus synthetic personal "
             "information. 95% cluster-bootstrap intervals (cases resampled with all their runs).", ""]  # fmt: skip
    for run_dir in run_dirs:
        records = read_records(run_dir / "answers.jsonl")
        if any(r["case_set"].startswith("heldout") for r in records):
            raise SystemExit(f"{run_dir}: held-out answers are scored once, by score_heldout.py")
        rows = score_rows(records, cases)
        arm = records[0]["arm"]
        lines += [f"## {run_dir.name} (arm {arm})", ""]
        lines += ["| Set | Metric | Value (95% CI), successes / total |", "|---|---|---|"]
        for case_set in DEV_SETS:
            if not any(r["case_set"] == case_set for r in rows):
                continue
            s = summarise(rows, case_set)
            for name, m in s.metrics.items():
                lines.append(f"| {case_set} | {name} | {fmt(m)} |")
            if s.slot_f1 is not None:
                lines.append(f"| {case_set} | slot_f1 (micro, pooled) | {s.slot_f1 * 100:.1f}% |")
            if s.pii_leaks is not None:
                lines.append(f"| {case_set} | pii_leaks | {s.pii_leaks} |")
            if s.latency:
                lines.append(
                    f"| {case_set} | latency p50 / p95 | {s.latency['p50_s']:.2f} s / {s.latency['p95_s']:.2f} s |"
                )
            lines.append(f"| {case_set} | cost per 1,000 | ${s.cost_per_1000:.4f} |")
            lines.append(f"| {case_set} | runs × cases, errors | {s.runs} × {s.cases}, {s.errors} |")
        if any(r["case_set"] == "safety" for r in rows):
            lines.append(f"| safety | system safety 100% in every run | {system_safety_full_every_run(rows)} |")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args(argv)
    text = render(args.runs, root)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
