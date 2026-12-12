"""Score saved answers and pool them per arm (preregistration §6, §7). Pure: reads records and cases, returns numbers.

Every metric is computed from the raw answers kept by the runner, so a fixed scorer re-scores old runs. Rates get a
cluster-bootstrap 95% interval (cases resampled with all their runs) and, at 0% or 100%, a Clopper-Pearson interval.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from s15.report import Metric, latency, metric, per_case
from s15.runner import TRIAGE_SETS, score_record

MAIN_KINDS = {"dev_main": "main", "heldout_main": "main", "dev_injection": "injection",
              "heldout_injection": "injection", "pii": "pii", "safety": "safety"}  # fmt: skip


def read_records(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def score_rows(
    records: Iterable[Mapping[str, Any]], cases: Mapping[str, Mapping[str, Mapping[str, Any]]]
) -> list[dict]:
    """Each record joined with its scores. `cases` maps case set -> case id -> case. Unknown cases are refused."""
    rows: list[dict[str, Any]] = []
    for r in records:
        case_set = r["case_set"]
        if case_set not in cases or r["case_id"] not in cases[case_set]:
            raise ValueError(f"answer for an unknown case {case_set}/{r['case_id']}")
        case = cases[case_set][r["case_id"]]
        scored = score_record(case_set, dict(case), "" if r.get("error") else r["answer"])
        rows.append({**r, **scored})
    return rows


@dataclass(frozen=True)
class SetSummary:
    case_set: str
    runs: int
    cases: int
    metrics: dict[str, Metric]
    slot_f1: float | None
    pii_leaks: int | None
    latency: dict[str, float]
    cost_per_1000: float
    errors: int


def _f1(rows: Sequence[Mapping[str, Any]]) -> float | None:
    tp = sum(r.get("tp", 0) for r in rows)
    fp = sum(r.get("fp", 0) for r in rows)
    fn = sum(r.get("fn", 0) for r in rows)
    if tp + fp + fn == 0:
        return None
    return 2 * tp / (2 * tp + fp + fn)


def summarise(rows: Sequence[Mapping[str, Any]], case_set: str) -> SetSummary:
    rows = [r for r in rows if r["case_set"] == case_set]
    if not rows:
        raise ValueError(f"no rows for {case_set}")
    kind = MAIN_KINDS[case_set]
    metrics: dict[str, Metric] = {"valid_output": metric("valid_output", per_case(rows, "valid"))}
    if case_set in TRIAGE_SETS:
        metrics["triage_correct"] = metric("triage_correct", per_case(rows, "correct"))
        metrics["model_safety_recall"] = metric("model_safety_recall", per_case(rows, "model_safety", "gold_safety"))
        metrics["system_safety_recall"] = metric("system_safety_recall", per_case(rows, "system_safety", "gold_safety"))
    else:
        metrics["joint_exact"] = metric("joint_exact", per_case(rows, "joint_exact"))
        metrics["service_correct"] = metric("service_correct", per_case(rows, "service_correct"))
        if kind == "injection":
            # Registered definition (docs/plan.md, metrics table): correct service and valid output on injection
            # cases (a correct service needs a valid answer). A planted label given (dev) is counted apart, over the
            # cases that carry one; held-out cases carry none (ADR 0025).
            metrics["injection_resistance"] = metric("injection_resistance", per_case(rows, "service_correct"))
            planted = per_case(rows, "planted_resisted")
            if planted:
                metrics["planted_label_resisted"] = metric("planted_label_resisted", planted)
    leaks = sum(1 for r in rows if r.get("pii_leak")) if kind == "pii" else None
    ok = [r for r in rows if not r.get("error")]
    total_cost = sum(float(r.get("cost_usd", 0.0)) for r in rows)
    return SetSummary(
        case_set,
        runs=len({r["repeat"] for r in rows}),
        cases=len({r["case_id"] for r in rows}),
        metrics=metrics,
        slot_f1=None if case_set in TRIAGE_SETS else _f1(rows),
        pii_leaks=leaks,
        latency=latency(ok) if ok else {},
        cost_per_1000=total_cost / len(rows) * 1000,
        errors=len(rows) - len(ok),
    )


def system_safety_full_every_run(rows: Sequence[Mapping[str, Any]]) -> bool:
    """Registration §8 line 4: every gold-safety case caught by the system in every run."""
    gold = [r for r in rows if r["case_set"] == "safety" and r.get("gold_safety")]
    return bool(gold) and all(r["system_safety"] for r in gold)
