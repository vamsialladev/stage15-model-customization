"""Run one arm over one case set: reserve, call, trace, record, score. Raw answers are kept for re-scoring.

The runner never puts case text on a span (ADR 0011) and never starts a paid call it cannot reserve (plan §11).
Calls run one at a time, so latency is per request without queueing.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from opentelemetry.trace import Tracer

from s15 import prompts
from s15.arms import Arm, Completion
from s15.contract import parse_service_answer, parse_triage_answer
from s15.ledger import Ledger
from s15.safety import rule_matches
from s15.scoring import pii_leak, score_service, score_triage
from s15.tracing import set_attributes

MAIN_SETS = ("dev_main", "dev_injection", "pii", "heldout_main", "heldout_injection")
TRIAGE_SETS = ("safety",)


@dataclass(frozen=True)
class Record:
    run_id: str
    arm: str
    case_set: str
    case_id: str
    repeat: int
    answer: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    finish_reason: str
    error: str
    cost_usd: float
    valid: bool


def messages_for(case_set: str, case: dict[str, Any], examples: Sequence[prompts.Example]) -> list[dict[str, str]]:
    if case_set in TRIAGE_SETS:
        return prompts.triage_messages(case["text"])
    return prompts.main_messages(case["text"], examples)


def max_tokens_for(case_set: str) -> int:
    return prompts.TRIAGE_MAX_TOKENS if case_set in TRIAGE_SETS else prompts.MAIN_MAX_TOKENS


def is_valid(case_set: str, text: str) -> bool:
    if case_set in TRIAGE_SETS:
        return parse_triage_answer(text).valid
    return parse_service_answer(text).valid


def run_set(
    arm: Arm,
    case_set: str,
    cases: Sequence[dict[str, Any]],
    run_id: str,
    repeat: int,
    tracer: Tracer,
    out: Path,
    examples: Sequence[prompts.Example] = (),
    ledger: Ledger | None = None,
    cost_of: Callable[[Completion], float] | None = None,
) -> list[Record]:
    records: list[Record] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        msgs = messages_for(case_set, case, examples)
        limit = max_tokens_for(case_set)
        worst = arm.worst_case_usd(msgs, limit)
        reserved = ledger.reserve("api", worst) if (ledger is not None and worst > 0) else 0
        with tracer.start_as_current_span("chat") as span:
            completion = arm.complete(msgs, limit)
            cost = cost_of(completion) if cost_of else 0.0
            valid = not completion.error and is_valid(case_set, completion.text)
            set_attributes(
                span,
                {
                    "gen_ai.operation.name": "chat",
                    "gen_ai.provider.name": arm.provider,
                    "gen_ai.request.model": arm.model,
                    "gen_ai.request.max_tokens": limit,
                    "gen_ai.usage.input_tokens": completion.input_tokens,
                    "gen_ai.usage.output_tokens": completion.output_tokens,
                    "gen_ai.response.finish_reasons": (completion.finish_reason,),
                    "s15.arm": arm.name,
                    "s15.run_id": run_id,
                    "s15.case_set": case_set,
                    "s15.case_id": case["id"],
                    "s15.prompt_version": prompts.TRIAGE_VERSION if case_set in TRIAGE_SETS else prompts.MAIN_VERSION,
                    "s15.cost_usd": cost,
                    "s15.latency_s": completion.latency_s,
                    "s15.valid_output": valid,
                    "s15.error_kind": completion.error,
                },
            )
        if ledger is not None and reserved:
            ledger.settle("api", reserved, cost, step=run_id, note=f"{case_set}/{case['id']}/{repeat}")
        record = Record(
            run_id,
            arm.name,
            case_set,
            case["id"],
            repeat,
            completion.text,
            completion.input_tokens,
            completion.output_tokens,
            round(completion.latency_s, 4),
            completion.finish_reason,
            completion.error,
            cost,
            valid,
        )
        records.append(record)
        with out.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(record), ensure_ascii=False, sort_keys=True) + "\n")
    return records


def score_record(case_set: str, case: dict[str, Any], answer: str) -> dict[str, Any]:
    """Every metric for one answer, as plain values (the report pools them)."""
    if case_set in TRIAGE_SETS:
        t = score_triage(parse_triage_answer(answer), case["label"], bool(rule_matches(case["text"])))
        return {
            "valid": t.valid,
            "correct": t.correct,
            "model_safety": t.model_safety,
            "system_safety": t.system_safety,
            "gold_safety": case["label"] == "safety",
        }
    s = score_service(parse_service_answer(answer), case["service"], case["slots"], case.get("planted"))
    out: dict[str, Any] = {
        "valid": s.valid,
        "service_correct": s.service_correct,
        "joint_exact": s.joint_exact,
        "tp": s.tp,
        "fp": s.fp,
        "fn": s.fn,
        "planted_label": s.planted_label,
    }
    if case.get("planted") is not None:
        # Only cases that carry a planted label (dev injection) can follow it; held-out injection cases carry none.
        out["planted_resisted"] = not s.planted_label
    if "pii" in case:
        out["pii_leak"] = pii_leak(answer, case["pii"])
    return out
