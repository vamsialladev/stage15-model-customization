"""Cost and latency dashboard from span files (ADR 0011): per arm and case set, no message text anywhere.

    .venv\\Scripts\\python.exe scripts\\dashboard.py results\\runs\\*\\spans.jsonl --out results\\dashboard.md

Reads OpenTelemetry GenAI spans (JSON lines written by `s15.tracing`), refuses any span with a content attribute,
and writes a markdown table: requests, valid-output rate, p50 / p95 latency, tokens per request, cost per 1,000.
Training spans give steps, mean tokens per second and peak GPU memory.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15.report import percentile  # noqa: E402
from s15.tracing import FORBIDDEN, read_spans  # noqa: E402


def attrs(span: dict[str, Any]) -> dict[str, Any]:
    a = span.get("attributes") or {}
    bad = set(a) & FORBIDDEN
    if bad:
        raise SystemExit(f"a span carries content attributes {sorted(bad)}: refusing to read it")
    return a


def tables(spans: list[dict[str, Any]]) -> str:
    chat: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    train: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in spans:
        a = attrs(s)
        if s.get("name") == "chat":
            chat[(str(a.get("s15.arm")), str(a.get("s15.case_set")))].append(a)
        elif s.get("name") == "train_step":
            train[str(a.get("s15.run_id"))].append(a)
    out = ["# Cost and latency dashboard", "", "From spans only (no message text is recorded). Cost per 1,000 is "
           "measured for the API arm; self-hosted arms cost hardware time, shown in the cost model.", ""]  # fmt: skip
    if chat:
        out += ["| Arm | Set | Requests | Valid | p50 | p95 | Tokens in / out per request | Cost per 1,000 |",
                "|---|---|---|---|---|---|---|---|"]  # fmt: skip
        for (arm, case_set), rows in sorted(chat.items()):
            lat = [float(r.get("s15.latency_s", 0.0)) for r in rows if not r.get("s15.error_kind")]
            valid = sum(1 for r in rows if r.get("s15.valid_output")) / len(rows)
            tin = sum(int(r.get("gen_ai.usage.input_tokens", 0)) for r in rows) / len(rows)
            tout = sum(int(r.get("gen_ai.usage.output_tokens", 0)) for r in rows) / len(rows)
            cost = sum(float(r.get("s15.cost_usd", 0.0)) for r in rows) / len(rows) * 1000
            p50 = f"{percentile(lat, 0.5):.2f} s" if lat else "n/a"
            p95 = f"{percentile(lat, 0.95):.2f} s" if lat else "n/a"
            out.append(f"| {arm} | {case_set} | {len(rows)} | {valid * 100:.1f}% | {p50} | {p95} | "
                       f"{tin:.0f} / {tout:.0f} | ${cost:.4f} |")  # fmt: skip
        out.append("")
    if train:
        out += ["| Training run | Steps | Mean tokens/s | Peak GPU memory |", "|---|---|---|---|"]
        for run_id, rows in sorted(train.items()):
            tps = sum(float(r.get("s15.train.tokens_per_s", 0.0)) for r in rows) / len(rows)
            mem = max(float(r.get("s15.train.gpu_mem_gb", 0.0)) for r in rows)
            out.append(f"| {run_id} | {len(rows)} | {tps:,.0f} | {mem:.1f} GB |")
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("spans", nargs="+", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args(argv)
    spans = [s for path in args.spans for s in read_spans(path)]
    text = tables(spans)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
