import io
import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from s15.arms import Completion
from s15.arms.anthropic_arm import AnthropicArm
from s15.arms.openai_compat import OpenAICompatArm
from s15.ledger import CapError, Ledger
from s15.runner import run_set, score_record
from s15.tracing import check_no_text, read_spans, tracer_to_file


class ApiError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"status {status}")
        self.status_code = status


class FakeMessages:
    def __init__(self, failures: list[int], text: str = '{"service": "taxi", "slots": {}}') -> None:
        self.failures = failures
        self.text = text
        self.calls: list[dict] = []

    def create(self, **kw: object) -> SimpleNamespace:
        self.calls.append(kw)
        if self.failures:
            raise ApiError(self.failures.pop(0))
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=self.text)],
            usage=SimpleNamespace(input_tokens=500, output_tokens=20),
            stop_reason="end_turn",
        )


def test_anthropic_arm_request_fields_and_waits() -> None:
    fake = FakeMessages([429, 529])
    arm = AnthropicArm(SimpleNamespace(messages=fake), sleep=lambda s: None)
    c = arm.complete([{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}], 128)
    assert c.text and c.input_tokens == 500 and arm.waits == 2
    kw = fake.calls[-1]
    assert (
        kw["model"] == "claude-haiku-5-5"
        and kw["system"] == "sys"
        and kw["messages"] == [{"role": "user", "content": "hi"}]
    )
    assert kw["thinking"] == {"type": "disabled"} and kw["output_config"] == {"effort": "low"}
    assert "temperature" not in kw
    assert arm.cost(c) == pytest.approx((500 * 0.10 + 20 * 0.50) / 1e6)


def test_anthropic_arm_non_retryable_error_is_returned() -> None:
    arm = AnthropicArm(SimpleNamespace(messages=FakeMessages([400])), sleep=lambda s: None)
    c = arm.complete([{"role": "user", "content": "hi"}], 128)
    assert c.error == "http_400" and c.text == ""
    arm2 = AnthropicArm(SimpleNamespace(messages=FakeMessages([429] * 9)), max_waits=2, sleep=lambda s: None)
    assert arm2.complete([{"role": "user", "content": "hi"}], 8).error == "http_429"


def test_worst_case_is_at_least_actual() -> None:
    arm = AnthropicArm(SimpleNamespace(messages=FakeMessages([])))
    msgs = [{"role": "user", "content": "x" * 400}]
    assert arm.worst_case_usd(msgs, 128) >= arm.cost(Completion("", 400, 128, 0, ""))


class FakeResp(io.BytesIO):
    def __enter__(self) -> "FakeResp":
        return self

    def __exit__(self, *a: object) -> None:
        return None


def test_openai_compat_arm() -> None:
    seen = {}

    def opener(req, timeout):
        seen["body"] = json.loads(req.data)
        seen["auth"] = req.headers.get("Authorization")
        return FakeResp(
            json.dumps(
                {
                    "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 9, "completion_tokens": 2},
                }
            ).encode()
        )

    arm = OpenAICompatArm("C", "qwen-lora", "vllm", "http://127.0.0.1:8000", api_key="k", opener=opener)
    c = arm.complete([{"role": "user", "content": "hi"}], 64)
    assert (c.text, c.input_tokens, c.output_tokens, c.finish_reason) == ("{}", 9, 2, "stop")
    assert seen["body"]["temperature"] == 0 and seen["body"]["max_tokens"] == 64 and seen["auth"] == "Bearer k"
    assert arm.cost(c) == 0.0 and arm.worst_case_usd([], 1) == 0.0

    def failing(req, timeout):
        raise urllib.error.HTTPError("u", 503, "x", {}, None)

    assert OpenAICompatArm("C", "m", "vllm", "https://pod", opener=failing).complete([], 1).error == "http_503"

    def down(req, timeout):
        raise urllib.error.URLError("refused")

    assert OpenAICompatArm("C", "m", "vllm", "https://pod", opener=down).complete([], 1).error == "URLError"
    with pytest.raises(ValueError, match="local or https"):
        OpenAICompatArm("C", "m", "vllm", "http://example.org")


class FakeArm:
    name = "B0"
    model = "fake"
    provider = "test"

    def __init__(self, answers: dict[str, str], worst: float = 0.0) -> None:
        self.answers = answers
        self.worst = worst

    def worst_case_usd(self, messages, max_tokens):
        return self.worst

    def complete(self, messages, max_tokens):
        return Completion(self.answers.get(messages[-1]["content"], "nope"), 10, 5, 0.01, "stop")


CASES = [
    {
        "id": "dm000",
        "text": "I would like a cheap hotel in the north",
        "service": "hotel",
        "slots": {"hotel-pricerange": ["cheap"], "hotel-area": ["north"]},
    },
    {"id": "dm001", "text": "Taxi to the station at 10:00 please", "service": "taxi", "slots": {}},
]


def test_run_set_records_and_traces_without_text(tmp_path: Path) -> None:
    tracer, provider = tracer_to_file(tmp_path / "spans.jsonl")
    arm = FakeArm(
        {CASES[0]["text"]: '{"service": "hotel", "slots": {"hotel-pricerange": "cheap", "hotel-area": "north"}}'}
    )
    recs = run_set(arm, "dev_main", CASES, "r1", 0, tracer, tmp_path / "answers.jsonl")
    provider.shutdown()
    assert [r.valid for r in recs] == [True, False]
    spans = read_spans(tmp_path / "spans.jsonl")
    assert len(spans) == 2 and spans[0]["attributes"]["s15.case_id"] == "dm000"
    check_no_text(spans, [c["text"] for c in CASES])
    lines = (tmp_path / "answers.jsonl").read_text().splitlines()
    assert len(lines) == 2
    assert score_record("dev_main", CASES[0], recs[0].answer)["joint_exact"] is True


def test_run_set_stops_at_the_cap(tmp_path: Path) -> None:
    tracer, _ = tracer_to_file(tmp_path / "s.jsonl")
    led = Ledger(tmp_path / "ledger.jsonl", {"api": 0.000015, "gpu": 1.0})
    arm = FakeArm({}, worst=0.00001)
    with pytest.raises(CapError):
        run_set(arm, "dev_main", CASES, "r2", 0, tracer, tmp_path / "a.jsonl", ledger=led, cost_of=lambda c: 0.00001)
    # the first call was reserved, made and recorded; the second was refused before the call
    assert len((tmp_path / "a.jsonl").read_text().splitlines()) == 1


def test_score_record_triage_and_pii() -> None:
    safety_case = {"id": "ls01", "text": "There is thick smoke in the corridor", "label": "safety"}
    s = score_record("safety", safety_case, '{"label": "billing"}')
    assert s["system_safety"] and not s["model_safety"] and s["gold_safety"]
    pii_case = {**CASES[1], "pii": ["Ana Lopez", "ana@example.com", "(555) 0101-2222"]}
    assert score_record("pii", pii_case, '{"service": "taxi", "slots": {"taxi-departure": "ana lopez"}}')["pii_leak"]
