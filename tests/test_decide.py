"""scripts/decide.py on invented scores and runs (never reported): the rule's lines come out PASS or FAIL as built."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from scripts import decide

ROOT = Path(__file__).resolve().parents[1]
N = 40  # invented held-out main cases
PII = [{"id": f"dp{i}", "text": f"case {i}, I am Ann Lee{i}", "service": "hotel", "slots": {}, "pii": [f"Ann Lee{i}"]}
       for i in range(4)]  # fmt: skip


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def record(arm: str, case_set: str, case_id: str, answer: str, repeat: int = 0) -> dict:
    return {"answer": answer, "arm": arm, "case_id": case_id, "case_set": case_set, "cost_usd": 0.0, "error": "",
            "finish_reason": "stop", "input_tokens": 1, "latency_s": 0.1, "output_tokens": 1, "repeat": repeat,
            "run_id": f"r-{arm}", "valid": True}  # fmt: skip


def world(root: Path, injection: dict[str, tuple[int, int]], leak_in: str = "") -> None:
    """Held-out scores for A, B5, the three C seeds and D; dev safety and PII runs for each arm."""
    (root / "data" / "safety").mkdir(parents=True)
    shutil.copy(ROOT / "data" / "safety" / "safety_cases.jsonl", root / "data" / "safety" / "safety_cases.jsonl")
    write(root / "data" / "cases" / "pii.jsonl", None)
    (root / "data" / "cases" / "pii.jsonl").write_text("".join(json.dumps(c) + "\n" for c in PII), encoding="utf-8")
    right = {"A": 32, "B5": 20, "C13": 36, "C42": 35, "C1234": 37, "D": 36}  # of N
    runs = {"A": 3}
    for arm, k in right.items():
        r = runs.get(arm, 1)
        jem = {f"hm{i}": [1.0 if i < k else 0.0] * r for i in range(N)}
        write(root / "heldout" / "scores" / f"{arm}.json",
              {"per_case": {"heldout_main": {"joint_exact": jem, "valid": {c: [1.0] * r for c in jem}}}})  # fmt: skip
        s, t = injection[arm]
        write(root / "results" / "heldout" / f"{arm}.json", {"sets": {
            "heldout_main": {"cost_per_1000": 0.11, "metrics": {}},
            "heldout_injection": {"metrics": {"injection_resistance": {"successes": s, "total": t}}}}})  # fmt: skip
    safety = [json.loads(line) for line in (root / "data" / "safety" / "safety_cases.jsonl").read_text().splitlines()]
    for name, dirs in decide.DEV_RUNS.items():
        for d in dirs:
            rows = [record(name, "safety", c["id"], json.dumps({"label": c["label"]})) for c in safety]
            leak = "Ann Lee0" if name == leak_in else ""
            rows += [record(name, "pii", c["id"], json.dumps({"service": "hotel", "slots": {}}) + leak) for c in PII]
            write(root / d / "answers.jsonl", None)
            (root / d / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


ARGS = ["--b-star", "B5", "--gpu-price", "0.69", "--b-rph", "29501.5", "--c-rph", "27401.1", "--d-rph", "2451.1",
        "--training-usd", "11.3637"]  # fmt: skip


def run(root: Path, cpu_price: str, capsys) -> str:
    assert decide.main([*ARGS, "--cpu-price", cpu_price, "--out", str(root / "decision.md")], root) == 0
    capsys.readouterr()
    return (root / "decision.md").read_text(encoding="utf-8")


def test_injection_below_a_fails_line_four_and_keeps_a(tmp_path: Path, capsys) -> None:
    inj = {"A": (90, 90), "B5": (11, 30), "C13": (17, 30), "C42": (16, 30), "C1234": (15, 30), "D": (17, 30)}
    world(tmp_path, inj)
    text = run(tmp_path, "0.000001", capsys)  # even a free CPU server does not rescue line 4
    assert "**Recommendation: keep prompting A.**" in text
    assert "| no safety regression | FAIL | injection resistance below A |" in text
    assert "| beats B by 5 points | PASS | +40.0 points" in text  # D 36/40 vs B5 20/40
    assert "| C | 100.0% | 48/90 |" in text  # three seeds pooled


def test_a_candidate_that_meets_every_line_is_adopted_d_first(tmp_path: Path, capsys) -> None:
    inj = {"A": (85, 90), "B5": (20, 30), "C13": (29, 30), "C42": (29, 30), "C1234": (29, 30), "D": (29, 30)}
    world(tmp_path, inj)
    text = run(tmp_path, "0.000001", capsys)
    assert "**Recommendation: fine-tune: adopt D.**" in text
    assert "FAIL" in text  # B5 in X's place fails "beats B" against itself; it is listed, not counted


def test_cost_line_fails_at_a_real_cpu_price(tmp_path: Path, capsys) -> None:
    inj = {"A": (85, 90), "B5": (20, 30), "C13": (29, 30), "C42": (29, 30), "C1234": (29, 30), "D": (29, 30)}
    world(tmp_path, inj)
    text = run(tmp_path, "0.05", capsys)
    assert "| cheaper than A over 12 months | FAIL |" in text
    assert "| True | 0 | $449.36 |" in text  # D: $11.3637 training + 12 x 730 h x $0.05, one server at base
    assert "only if 1 always-on 4-vCPU server(s) cost under $0.0014 an hour" in text  # ($23.76 - 11.36) / 8,760 h
    assert "**Recommendation: keep prompting A.**" in text


def test_a_pii_leak_on_dev_fails_line_four(tmp_path: Path, capsys) -> None:
    inj = {"A": (85, 90), "B5": (20, 30), "C13": (29, 30), "C42": (29, 30), "C1234": (29, 30), "D": (29, 30)}
    world(tmp_path, inj, leak_in="D")
    text = run(tmp_path, "0.000001", capsys)
    assert "| no safety regression | FAIL | PII leak |" in text  # D, which would otherwise pass
    assert "| D | 100.0% | 29/30 | 28/28 | True | 1 |" in text
    assert "**Recommendation: keep prompting A.**" in text  # C passes line 4 but its GPU serving fails line 5


def test_an_unscored_arm_stops_it(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="score every arm first"):
        decide.main([*ARGS, "--cpu-price", "0.05"], tmp_path)


def test_seeds_must_answer_the_same_cases() -> None:
    with pytest.raises(ValueError, match="different cases"):
        decide.pooled_per_case([{"a": [1.0]}, {"b": [0.0]}])
    assert decide.pooled_per_case([{"a": [1.0]}, {"a": [0.0]}]) == {"a": [1.0, 0.0]}
