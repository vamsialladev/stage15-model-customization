"""The in-pod job's bookkeeping with a fake endpoint (no GPU, no network): answers, spans, run records, guards."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from s15.arms import Completion
from s15.pod import steps as st
from s15.tracing import check_no_text, read_spans
from scripts import pod_job
from tests.fixtures import SERVICES, SLOTS, unique_text


class FakeArm:
    provider = "fake"

    def __init__(self, name: str) -> None:
        self.name = name
        self.model = "fake"

    def worst_case_usd(self, messages, max_tokens) -> float:
        return 0.0

    def complete(self, messages, max_tokens) -> Completion:
        return Completion('{"service": "restaurant", "slots": {}}', 10, 5, 0.01, "stop")

    def cost(self, c) -> float:
        return 0.0


def write_cases(folder: Path) -> list[dict]:
    folder.mkdir(parents=True)
    rows = [{"id": f"dm{i}", "text": unique_text(i, "dm"), "service": SERVICES[i % 5],
             "slots": {SLOTS[SERVICES[i % 5]][0]: ["x"]} if i % 5 else {}} for i in range(10)]  # fmt: skip
    (folder / "dev_main.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (folder / "fewshot.jsonl").write_text("\n".join(json.dumps(r) for r in rows[:5]) + "\n", encoding="utf-8")
    return rows


def test_evaluate_writes_answers_spans_and_run_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = write_cases(tmp_path / "work" / "cases")
    monkeypatch.setattr(pod_job, "arm_for", lambda arm: (FakeArm(arm), 5 if arm == "B5" else 0))
    data = pod_job.Data(tmp_path / "work")
    summary = pod_job.evaluate("B5", ("dev_main",), 2, data, tmp_path / "out", "m4")
    exact = sum(1 for r in rows if r["service"] == "restaurant" and not r["slots"])
    assert exact == 2  # rows 0 and 5: the count below is not vacuous
    assert summary == {f"dev_main/{k}": {"n": 10, "valid": 10, "errors": 0, "joint_exact": 2} for k in (0, 1)}
    folder = tmp_path / "out" / "runs" / "m4-B5"
    assert len((folder / "answers.jsonl").read_text(encoding="utf-8").splitlines()) == 20
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    assert run["params"]["shots"] == 5 and run["arm"] == "B5"
    check_no_text(read_spans(folder / "spans.jsonl"), [r["text"] for r in rows])


def test_job_refuses_heldout_outside_m5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sneaky = [st.Step("data"), st.Step("eval", "B0", ("heldout_main",))]
    monkeypatch.setattr(st, "plan", lambda task, b_star="": sneaky)
    with pytest.raises(RuntimeError, match="held-out"):
        pod_job.run_task("m4", tmp_path, tmp_path / "out", tmp_path / "in", "")


def test_arm_endpoints_stay_on_the_pod() -> None:
    for arm in ("B0", "B5", "C13", "D"):
        endpoint, _ = pod_job.arm_for(arm)
        assert endpoint.base_url.startswith("http://127.0.0.1:")
    assert pod_job.arm_for("B5")[1] == 5 and pod_job.arm_for("C42")[0].model == "c42"
    with pytest.raises(ValueError):
        pod_job.arm_for("Z")
