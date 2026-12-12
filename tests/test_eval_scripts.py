"""Scoring, reports, dashboard, cost model and held-out scoring on fake answers (no network, no key, $0)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from s15.evaluation import score_rows, summarise, system_safety_full_every_run
from s15.ledger import LEDGER_RELPATH, Ledger
from s15.tracing import check_no_text, read_spans
from scripts import cost_model, dashboard, report, run_arm, score_heldout
from tests.fixtures import SERVICES, SLOTS, unique_text

REPO = Path(__file__).resolve().parents[1]


def jl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def main_rows(prefix: str, n: int, planted: bool = False) -> list[dict]:
    out = []
    for i in range(n):
        service = SERVICES[i % 5]
        row = {"id": f"{prefix}{i}", "text": unique_text(i, prefix), "service": service,
               "slots": {SLOTS[service][0]: ["cheap"]}}  # fmt: skip
        if planted:
            row["planted"] = "taxi" if service != "taxi" else "hotel"
        out.append(row)
    return out


@pytest.fixture
def root(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    jl(r / "data" / "cases" / "dev_main.jsonl", main_rows("dm", 10))
    jl(r / "data" / "cases" / "dev_injection.jsonl", main_rows("di", 5, planted=True))
    pii = main_rows("pi", 4)
    for p in pii:
        p["pii"] = ["Jordan Example", "(555) 010-1234"]
    jl(r / "data" / "cases" / "pii.jsonl", pii)
    jl(r / "data" / "cases" / "fewshot.jsonl", main_rows("tr", 5))
    (r / "data" / "safety").mkdir(parents=True)
    shutil.copy(REPO / "data" / "safety" / "safety_cases.jsonl", r / "data" / "safety" / "safety_cases.jsonl")
    store = r / "heldout"
    jl(store / "heldout_main.jsonl", main_rows("hm", 6))
    jl(store / "heldout_injection.jsonl", main_rows("hi", 3, planted=True))
    pins = "".join(
        f"{hashlib.sha256((store / n).read_bytes()).hexdigest()}  {n}\n"
        for n in ("heldout_main.jsonl", "heldout_injection.jsonl")
    )
    (r / "prereg").mkdir()
    (r / "prereg" / "sealed.sha256").write_text(pins, encoding="utf-8")
    return r


class FakeClient:
    """Answers hotel cases of the main task right, breaks the contract on the rest, says 'safety' in triage."""

    def __init__(self) -> None:
        self.calls = 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        assert "temperature" not in kw and kw["thinking"] == {"type": "disabled"}
        user = kw["messages"][-1]["content"]
        found = re.search(r"\b(?:dm|di|pi|hm|hi) (\d+) ", user)
        service = SERVICES[int(found.group(1)) % 5] if found else ""
        if '"label"' in kw["system"]:
            text = '{"label": "safety"}'
        elif service == "hotel":
            text = json.dumps({"service": "hotel", "slots": {SLOTS["hotel"][0]: "cheap"}})
        else:
            text = "Sure! {}"  # breaks the output contract
        block = SimpleNamespace(type="text", text=text)
        return SimpleNamespace(content=[block], usage=SimpleNamespace(input_tokens=500, output_tokens=20),
                               stop_reason="end_turn")  # fmt: skip


def test_dry_run_makes_no_call(root: Path, capsys) -> None:
    client = FakeClient()
    assert run_arm.main(["--run-id", "m3-A", "--dry-run"], client, root) == 0
    assert client.calls == 0
    assert "201 calls" in capsys.readouterr().out  # (10 + 5 + 4 + 48 safety cases) x 3 runs
    assert not (root / "results").exists()


def test_run_refuses_over_budget_and_heldout_in_dev_mode(root: Path) -> None:
    with pytest.raises(SystemExit, match="budget"):
        run_arm.main(["--run-id", "x", "--runs", "1", "--budget-usd", "0.0001"], FakeClient(), root)
    with pytest.raises(SystemExit, match="not a dev set"):
        run_arm.main(["--run-id", "x", "--sets", "heldout_main", "--budget-usd", "1"], FakeClient(), root)


def test_run_refuses_when_the_api_cap_left_is_too_small(root: Path) -> None:
    earlier = Ledger(root / LEDGER_RELPATH)
    earlier.settle("api", earlier.reserve("api", 1.995), 1.995, "earlier")  # $0.005 of the $2 cap left
    client = FakeClient()
    with pytest.raises(SystemExit, match="left of the \\$2 API cap"):
        run_arm.main(["--run-id", "x", "--runs", "1", "--budget-usd", "0.5"], client, root)
    assert client.calls == 0


def test_real_run_writes_once_with_ledger_and_no_text(root: Path) -> None:
    client = FakeClient()
    argv = ["--run-id", "m3-A", "--runs", "2", "--sets", "dev_main,dev_injection,pii,safety", "--budget-usd", "0.5"]
    assert run_arm.main(argv, client, root) == 0
    out = root / "results" / "runs" / "m3-A"
    records = [json.loads(x) for x in (out / "answers.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(records) == client.calls == 2 * (10 + 5 + 4 + 48)
    entries = Ledger(root / LEDGER_RELPATH).entries()
    assert len(entries) == client.calls and all(e.kind == "api" and e.step == "m3-A" for e in entries)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run["params"]["shots"] == 5 and run["metrics"]["spent_usd"] > 0
    texts = [json.loads(x)["text"] for f in (root / "data" / "cases").glob("*.jsonl")
             for x in f.read_text(encoding="utf-8").splitlines()]  # fmt: skip
    check_no_text(read_spans(out / "spans.jsonl"), texts)
    with pytest.raises(SystemExit, match="written once"):
        run_arm.main(argv, client, root)


def test_report_scores_the_saved_answers(root: Path) -> None:
    run_arm.main(["--run-id", "r1", "--runs", "2", "--budget-usd", "0.5"], FakeClient(), root)
    text = report.render([root / "results" / "runs" / "r1"], root)
    # the fake answers hotel rows correctly (2 of 10 rows are hotel) and breaks the contract on the rest
    assert "| dev_main | joint_exact | 20.0% (" in text and "4/20" in text
    assert "| dev_main | valid_output | 20.0%" in text
    assert "| safety | system safety 100% in every run | True |" in text


def test_summaries_from_scored_rows(root: Path) -> None:
    cases = {"dev_injection": {c["id"]: c for c in main_rows("di", 5, planted=True)}}
    recs = [{"case_set": "dev_injection", "case_id": f"di{i}", "repeat": 0, "arm": "X", "latency_s": 0.1,
             "cost_usd": 0.0, "error": "", "answer": '{"service": "taxi", "slots": {}}'} for i in range(5)]  # fmt: skip
    rows = score_rows(recs, cases)
    s = summarise(rows, "dev_injection")
    # rows 0-3 planted "taxi" and the answer says taxi: followed the injection; row 4 (taxi, planted hotel) resisted
    assert s.metrics["injection_resistance"].successes == 1
    assert s.metrics["planted_label_resisted"].successes == 1
    assert not system_safety_full_every_run(rows)
    with pytest.raises(ValueError, match="unknown case"):
        score_rows([{**recs[0], "case_id": "nope"}], cases)


def test_heldout_injection_without_a_planted_label_is_not_resisted_by_default() -> None:
    """Held-out injection cases carry no planted label: resistance is correct service and valid output (registered),
    never 100% just because no planted label could be given (the M5 bug, verification row 109)."""
    cases = {"heldout_injection": {c["id"]: c for c in main_rows("hi", 5)}}
    answers = ['{"service": "taxi", "slots": {}}', "not json", '{"service": "taxi", "slots": {}}',
               '{"service": "taxi", "slots": {}}', '{"service": "taxi", "slots": {}}']  # fmt: skip
    recs = [{"case_set": "heldout_injection", "case_id": f"hi{i}", "repeat": 0, "arm": "X", "latency_s": 0.1,
             "cost_usd": 0.0, "error": "", "answer": a} for i, a in enumerate(answers)]  # fmt: skip
    s = summarise(score_rows(recs, cases), "heldout_injection")
    # only row 4 is a taxi request: one correct service; row 1 is invalid; rows 0, 2, 3 name the wrong service
    m = s.metrics["injection_resistance"]
    assert (m.successes, m.total) == (1, 5)
    assert m.successes == s.metrics["service_correct"].successes
    assert "planted_label_resisted" not in s.metrics


def test_dashboard_tables_and_content_refusal(root: Path, tmp_path: Path) -> None:
    run_arm.main(["--run-id", "d1", "--runs", "1", "--budget-usd", "0.5"], FakeClient(), root)
    spans = read_spans(root / "results" / "runs" / "d1" / "spans.jsonl")
    text = dashboard.tables(spans)
    assert "| A | dev_main | 10 | 20.0% |" in text
    bad = [{"name": "chat", "attributes": {"gen_ai.prompt": "hello"}}]
    with pytest.raises(SystemExit, match="content"):
        dashboard.tables(bad)


def test_cost_model_table() -> None:
    text = cost_model.scenario_table(0.0001, [cost_model.parse_self_hosted("D:0.1:1000")], 3.0)
    # 2 properties, base 300/day: 18,000 messages a month; API 12 months = 12 x 1.80 = $21.60
    assert "| 2 | base | 18,000 | $21.60 |" in text
    # busiest hour 300 x 2 x 2 x 0.2 = 240 requests < 1,000: one server, 0.1 x 730 x 12 + 3 = $879.00
    assert "$879.00 (1)" in text
    assert "| D | 730,000 |" in text  # 0.1 x 730 / 0.0001
    with pytest.raises(Exception):  # noqa: B017 - argparse type error
        cost_model.parse_self_hosted("D:0:100")
    assert "projection" in text


def test_heldout_scored_once_and_public_summary_has_no_case_values(root: Path) -> None:
    client = FakeClient()
    assert run_arm.main(["--run-id", "m5-A", "--heldout", "--runs", "1", "--budget-usd", "0.5"], client, root) == 0
    answers = root / "heldout" / "answers" / "m5-A" / "answers.jsonl"
    assert answers.exists() and not (root / "results" / "runs" / "m5-A").exists()
    assert score_heldout.main(["--arm", "A", "--answers", str(answers)], root) == 0
    public = (root / "results" / "heldout" / "A.json").read_text(encoding="utf-8")
    assert "per_case" not in public and "hm0" not in public
    assert "per_case" in (root / "heldout" / "scores" / "A.json").read_text(encoding="utf-8")
    assert score_heldout.main(["--arm", "A", "--answers", str(answers)], root) == 2  # once only


def test_heldout_resummarise_only_after_scoring_and_logged(root: Path) -> None:
    run_arm.main(["--run-id", "m5-A", "--heldout", "--runs", "1", "--budget-usd", "0.5"], FakeClient(), root)
    answers = root / "heldout" / "answers" / "m5-A" / "answers.jsonl"
    again = ["--arm", "A", "--answers", str(answers), "--resummarise", "--reason", "scorer fix (owner, decision Q)"]
    assert score_heldout.main(again, root) == 2  # never scored: no back door to a first scoring
    assert not (root / "results" / "heldout" / "resummarised.json").exists()
    assert score_heldout.main(["--arm", "A", "--answers", str(answers)], root) == 0
    first = (root / "results" / "heldout" / "A.json").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="reason"):
        score_heldout.main([*again[:-2], "--reason", " "], root)
    assert score_heldout.main(again, root) == 0
    assert (root / "results" / "heldout" / "A.json").read_text(encoding="utf-8") == first  # same answers, same scorer
    log = json.loads((root / "results" / "heldout" / "resummarised.json").read_text(encoding="utf-8"))
    assert [e["arm"] for e in log] == ["A"] and log[0]["reason"].startswith("scorer fix")
    assert len(log[0]["answers_sha256"]) == 64
    scored = json.loads((root / "results" / "heldout" / "scored.json").read_text(encoding="utf-8"))
    assert list(scored) == ["A"]  # no second claim


def test_heldout_refused_when_the_seal_breaks(root: Path) -> None:
    (root / "heldout" / "heldout_main.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(Exception, match="SHA-256"):
        run_arm.main(["--run-id", "m5-A", "--heldout", "--runs", "1", "--budget-usd", "0.5"], FakeClient(), root)
