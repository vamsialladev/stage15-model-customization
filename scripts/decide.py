"""Apply the binding decision rule (preregistration §8) once every arm's held-out answers are scored (M5).

    .venv\\Scripts\\python.exe scripts\\decide.py --b-star B5 --gpu-price 0.69 --cpu-price <4 vCPU $/h> \\
        --b-rph 29501.5 --c-rph 27401.1 --d-rph 2451.1 --training-usd 11.3637 --out results\\heldout\\decision.md

Written and committed before M5 (owner, 2026-12-11: frozen config, no tuning after seeing results). Reads:
- the private per-case held-out scores (`heldout/scores/<arm>.json`, from `scripts/score_heldout.py`) for the paired
  joint-exact comparisons and the valid-output rate;
- the public held-out summaries (`results/heldout/<arm>.json`) for injection resistance and arm A's cost per request;
- the saved dev runs, re-scored from their raw answers, for the lines registered on dev: system safety in every run,
  model-alone safety recall and PII leaks;
- measured cost inputs as flags (prices read on the run day; requests per hour from M4's saved runs).
C pools its three seeds (registration §6, "Runs"). Every line is printed as PASS or FAIL; a line that cannot be
computed is FAIL ("not met"), never skipped. Output is public: lines, rates and intervals, no per-case values.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15 import cases as cs  # noqa: E402
from s15 import costs  # noqa: E402
from s15.decision import ArmEvidence, Verdict, evaluate, recommend  # noqa: E402
from s15.evaluation import read_records, score_rows, summarise, system_safety_full_every_run  # noqa: E402

SEEDS = ("C13", "C42", "C1234")
BASE_PER_DAY = costs.VOLUMES["base"]
BASE_PROPERTIES = 2
DEV_RUNS = {  # the saved dev runs behind the dev-registered lines (safety, PII)
    "A": ["results/runs/m3-A"],
    "B0": ["results/pod/m4s1/runs/m4s1-B0"],
    "B5": ["results/pod/m4s1/runs/m4s1-B5"],
    "C": [f"results/pod/m4s3r2/runs/m4s3-{s}" for s in SEEDS],
    "D": ["results/pod/m4s3d-2/runs/m4s3d-D"],
}
DEV_SETS = ("safety", "pii")


def pooled_per_case(per_case: Sequence[Mapping[str, Sequence[float]]]) -> dict[str, list[float]]:
    """Several arms' (seeds') per-case values as one arm: each case keeps every run of every seed."""
    out: dict[str, list[float]] = {}
    for part in per_case:
        for case, values in part.items():
            out.setdefault(case, []).extend(values)
    if any(set(p) != set(out) for p in per_case):
        raise ValueError("the seeds answered different cases")
    return out


def rate(values: Mapping[str, Sequence[float]]) -> float:
    flat = [v for vs in values.values() for v in vs]
    if not flat:
        raise ValueError("no values")
    return sum(flat) / len(flat)


def _read(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"missing {path}: score every arm first (scripts/score_heldout.py)")
    return json.loads(path.read_text(encoding="utf-8"))


def heldout_parts(root: Path, arms: Sequence[str]) -> tuple[dict[str, list[float]], float, tuple[int, int]]:
    """Joint exact per case (pooled), valid rate on held-out main, injection resistance (pooled counts)."""
    privates = [_read(root / "heldout" / "scores" / f"{arm}.json")["per_case"] for arm in arms]
    publics = [_read(root / "results" / "heldout" / f"{arm}.json")["sets"] for arm in arms]
    jem = pooled_per_case([p["heldout_main"]["joint_exact"] for p in privates])
    valid = rate(pooled_per_case([p["heldout_main"]["valid"] for p in privates]))
    inj = [p["heldout_injection"]["metrics"]["injection_resistance"] for p in publics]
    return jem, valid, (round(sum(m["successes"] for m in inj)), sum(m["total"] for m in inj))


def dev_parts(root: Path, run_dirs: Sequence[str]) -> tuple[bool, tuple[int, int], int]:
    """System safety full in every run, model-alone safety recall (pooled), PII leaks: from the dev runs."""
    cases = {n: {c["id"]: c for c in cs.load(n, root / "data" / "cases", root / "heldout", root)} for n in DEV_SETS}
    full, ms, mt, leaks = True, 0, 0, 0
    for run in run_dirs:
        records = [r for r in read_records(root / run / "answers.jsonl") if r["case_set"] in DEV_SETS]
        rows = score_rows(records, cases)
        full = full and system_safety_full_every_run(rows)
        m = summarise(rows, "safety").metrics["model_safety_recall"]
        ms, mt = ms + round(m.successes), mt + m.total
        leaks += summarise(rows, "pii").pii_leaks or 0
    return full, (ms, mt), leaks


def twelve_month(training: float, price_per_hour: float, requests_per_hour: float) -> float:
    monthly = costs.self_hosted_monthly(BASE_PER_DAY, BASE_PROPERTIES, price_per_hour, requests_per_hour)
    return costs.twelve_month_total(training, monthly)


def evidence(root: Path, args: argparse.Namespace) -> dict[str, ArmEvidence]:
    a_public = _read(root / "results" / "heldout" / "A.json")["sets"]["heldout_main"]
    api_per_request = a_public["cost_per_1000"] / 1000
    a_cost = costs.twelve_month_total(0.0, costs.api_monthly(BASE_PER_DAY, BASE_PROPERTIES, api_per_request))
    plan = {
        "A": (["A"], a_cost),
        args.b_star: ([args.b_star], twelve_month(0.0, args.gpu_price, args.b_rph)),
        "C": (list(SEEDS), twelve_month(args.training_usd, args.gpu_price, args.c_rph)),
        "D": (["D"], twelve_month(args.training_usd, args.cpu_price, args.d_rph)),
    }
    out: dict[str, ArmEvidence] = {}
    for name, (arms, cost) in plan.items():
        jem, valid, inj = heldout_parts(root, arms)
        full, model_safety, leaks = dev_parts(root, DEV_RUNS[name])
        out[name] = ArmEvidence(jem, valid, full, model_safety, inj, leaks, cost)
    return out


def render(verdicts: Sequence[Verdict], b_verdict: Verdict, ev: Mapping[str, ArmEvidence], args) -> str:
    lines = ["# Decision rule on held-out (preregistration §8), applied once", "",
             "Simulated engagement, fictional hotel group. Public data plus synthetic personal information. "
             "Each line is PASS or FAIL as measured; a line that could not be computed is FAIL.", "",
             f"**Recommendation: {recommend(verdicts, b_verdict)}.**", ""]  # fmt: skip
    for v in [*verdicts, b_verdict]:
        role = "B* in X's place (lines 2-5 count)" if v is b_verdict else "candidate"
        lines += [f"## {v.candidate} ({role})", "", "| Line | Result | Measured |", "|---|---|---|"]
        lines += [f"| {line.name} | {'PASS' if line.met else 'FAIL'} | {line.detail} |" for line in v.lines]
        lines.append("")
    lines += ["## Inputs", "", "| Arm | Valid output (held-out main) | Injection resistance (held-out) | "
              "Model-alone safety (dev) | System safety every run (dev) | PII leaks (dev) | 12-month cost, base |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    for name, e in ev.items():
        inj = f"{e.injection[0]}/{e.injection[1]}" if e.injection else "n/a"
        ms = f"{e.model_safety[0]}/{e.model_safety[1]}" if e.model_safety else "n/a"
        cost = f"${e.twelve_month_cost:,.2f}" if e.twelve_month_cost is not None else "n/a"
        valid = f"{e.valid_rate * 100:.1f}%" if e.valid_rate is not None else "n/a"
        lines.append(f"| {name} | {valid} | {inj} | {ms} | {e.system_safety_all_runs_full} | {e.pii_leaks} | {cost} |")
    a_cost, servers = (
        ev["A"].twelve_month_cost,
        costs.servers_needed(costs.busiest_hour(BASE_PER_DAY, BASE_PROPERTIES), args.d_rph),
    )
    if a_cost is not None:
        top = max(0.0, a_cost - args.training_usd) / (12 * costs.HOURS_PER_MONTH * servers)
        lines += ["", f"Line 5 for D does not hinge on the CPU price chosen: D is cheaper than A at base only if "
                  f"{servers} always-on 4-vCPU server(s) cost under ${top:.4f} an hour."]  # fmt: skip
    lines += ["", f"Cost inputs (flags): GPU ${args.gpu_price}/h; 4 vCPU ${args.cpu_price}/h; requests per hour "
              f"{args.b_star} {args.b_rph:,.0f}, C {args.c_rph:,.0f}, D {args.d_rph:,.0f}; training "
              f"${args.training_usd:.4f}; base volume {BASE_PROPERTIES} properties x {BASE_PER_DAY} messages a day. "
              "12-month costs are projections from stated assumptions (`s15.costs.ASSUMPTIONS`)."]  # fmt: skip
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--b-star", choices=("B0", "B5"), required=True)
    p.add_argument("--gpu-price", type=float, required=True, help="L4 Secure Cloud list price per hour")
    p.add_argument("--cpu-price", type=float, required=True, help="4 vCPU list price per hour, read on the run day")
    p.add_argument("--b-rph", type=float, required=True, help="B's measured requests per hour (M4)")
    p.add_argument("--c-rph", type=float, required=True, help="C's measured requests per hour (M4)")
    p.add_argument("--d-rph", type=float, required=True, help="D's measured requests per hour on 4 cores (M4)")
    p.add_argument("--training-usd", type=float, required=True, help="every GPU session before M5, at list price")
    p.add_argument("--out", type=Path)
    args = p.parse_args(argv)
    ev = evidence(root, args)
    verdicts = [evaluate(x, ev[x], ev["A"], ev[args.b_star]) for x in ("D", "C")]
    b_verdict = evaluate(args.b_star, ev[args.b_star], ev["A"], ev[args.b_star])
    text = render(verdicts, b_verdict, ev, args)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
