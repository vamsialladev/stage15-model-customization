"""Run arm A (Claude Haiku 5.5, five-shot) on the dev sets (M3). Paid: only after the owner approves M3.

    .venv\\Scripts\\python.exe scripts\\run_arm.py --run-id m3-A --dry-run
    .venv\\Scripts\\python.exe scripts\\run_arm.py --run-id m3-A --budget-usd 0.50

`--dry-run` makes no call: it prints the number of calls and their summed worst case (one token per input byte plus
the answer limit), against the run budget and what is left of the $2 API cap. A real run refuses unless that worst
case fits both, reserves each call's worst case in the ledger before making it, and writes
`results/runs/<run-id>/` once (answers, spans without text, run record). With `--heldout` (M5 only) it checks the
seal first and writes to the private store instead; scoring is separate and once (`scripts/score_heldout.py`).
B, C and D run on the GPU pod (`scripts/pod.py`).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15 import cases as cs  # noqa: E402
from s15 import seal  # noqa: E402
from s15.arms.anthropic_arm import MODEL, AnthropicArm  # noqa: E402
from s15.ledger import LEDGER_RELPATH, Ledger  # noqa: E402
from s15.pod.preflight import read_env_file  # noqa: E402
from s15.runner import max_tokens_for, messages_for, run_set  # noqa: E402
from s15.tracing import tracer_to_file  # noqa: E402
from s15.tracking import Run  # noqa: E402

DEV_SETS = ("dev_main", "dev_injection", "pii", "safety")
SHOTS = 5  # decided while owner away (handoff row 6): A gets the same five examples as B5


HELDOUT_SETS = ("heldout_main", "heldout_injection")


def load_sets(names: list[str], root: Path, heldout: bool = False) -> dict[str, list[dict]]:
    allowed = HELDOUT_SETS if heldout else DEV_SETS
    for name in names:
        if name not in allowed:
            raise SystemExit(f"{name}: not a {'held-out' if heldout else 'dev'} set for this mode")
    if heldout:
        seal.check(root / "heldout", root / "prereg" / "sealed.sha256")
    return {n: cs.load(n, root / "data" / "cases", root / "heldout", root) for n in names}


def worst_case(arm: AnthropicArm, sets: dict[str, list[dict]], examples: list, runs: int) -> tuple[int, float]:
    calls, usd = 0, 0.0
    for name, rows in sets.items():
        for case in rows:
            usd += arm.worst_case_usd(messages_for(name, case, examples), max_tokens_for(name)) * runs
            calls += runs
    return calls, usd


def main(argv: list[str] | None = None, client: object | None = None, root: Path = ROOT) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run-id", required=True)
    p.add_argument("--sets", default=",".join(DEV_SETS))
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--budget-usd", type=float, default=0.0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--heldout", action="store_true", help="M5 only: held-out sets; answers go to the private store")
    args = p.parse_args(argv)
    if not args.run_id.replace("-", "").isalnum():
        raise SystemExit("run id: letters, digits and hyphens only")
    if args.heldout and args.sets == ",".join(DEV_SETS):
        args.sets = ",".join(HELDOUT_SETS)
    # held-out answers never enter the public tree
    out = (root / "heldout" / "answers" if args.heldout else root / "results" / "runs") / args.run_id
    sets = load_sets(args.sets.split(","), root, args.heldout)
    examples = cs.examples(cs.read_jsonl(root / "data" / "cases" / "fewshot.jsonl"))[:SHOTS]
    ledger = Ledger(root / LEDGER_RELPATH)
    arm = AnthropicArm(client)
    calls, worst = worst_case(arm, sets, examples, args.runs)
    left = ledger.remaining("api") / 1e6
    print(f"{calls} calls; worst case ${worst:.4f}; run budget ${args.budget_usd:.2f}; API cap left ${left:.4f}")
    if args.dry_run:
        return 0
    if worst > args.budget_usd:
        raise SystemExit("REFUSED: the worst case is above the run budget (--budget-usd, the owner's approval)")
    if worst > left:
        raise SystemExit("REFUSED: the worst case is above what is left of the $2 API cap")
    if out.exists():
        raise SystemExit(f"REFUSED: {out.relative_to(root)} exists; runs are written once")
    if client is None:
        key = read_env_file(root / ".env").get("ANTHROPIC_API_KEY", "")
        if not key:
            raise SystemExit("REFUSED: ANTHROPIC_API_KEY is not set (scripts\\set_env_secret.ps1)")
        import anthropic

        arm = AnthropicArm(anthropic.Anthropic(api_key=key, max_retries=0, timeout=30.0))
    tracer, provider = tracer_to_file(out / "spans.jsonl")
    summary: dict[str, dict[str, int]] = {}
    for name, rows in sets.items():
        for repeat in range(args.runs):
            recs = run_set(arm, name, rows, args.run_id, repeat, tracer, out / "answers.jsonl", examples, ledger,
                           arm.cost)  # fmt: skip
            summary[f"{name}/{repeat}"] = {"n": len(recs), "valid": sum(r.valid for r in recs),
                                           "errors": sum(bool(r.error) for r in recs)}  # fmt: skip
            print(f"{name} run {repeat}: {summary[f'{name}/{repeat}']}", flush=True)
    provider.shutdown()
    spent = sum(e.micros for e in ledger.entries() if e.step == args.run_id) / 1e6
    params = {"model": MODEL, "sets": list(sets), "runs": args.runs, "shots": SHOTS, "budget_usd": args.budget_usd}
    run = Run(args.run_id, "A", "eval", params=params, metrics=summary | {"spent_usd": spent})
    run.metrics["waits_429_529"] = arm.waits
    run.finish(out, root)
    print(f"done: ${spent:.4f} spent; {arm.waits} rate-limit waits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
