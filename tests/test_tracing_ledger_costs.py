import json
from pathlib import Path

import pytest

from s15 import costs
from s15.ledger import CapError, Ledger, to_micros
from s15.tracing import TraceContentError, check_no_text, read_spans, set_attributes, tracer_to_file
from s15.tracking import Run, config_hash


def test_forbidden_and_unknown_attributes_refused(tmp_path: Path) -> None:
    tracer, provider = tracer_to_file(tmp_path / "spans.jsonl")
    with tracer.start_as_current_span("chat") as span:
        with pytest.raises(TraceContentError, match="content"):
            set_attributes(span, {"gen_ai.input.messages": "hello"})
        with pytest.raises(TraceContentError, match="allow-list"):
            set_attributes(span, {"guest.message": "hello"})
        with pytest.raises(TraceContentError, match="long string"):
            set_attributes(span, {"s15.error_kind": "x" * 200})
        set_attributes(span, {"gen_ai.request.model": "m", "s15.arm": "A", "gen_ai.usage.input_tokens": 3})
    provider.shutdown()
    spans = read_spans(tmp_path / "spans.jsonl")
    assert spans[0]["attributes"] == {"gen_ai.request.model": "m", "s15.arm": "A", "gen_ai.usage.input_tokens": 3}


def test_check_no_text_finds_leaks() -> None:
    texts = ["I would like a cheap hotel in the north please"]
    clean = [{"name": "chat", "attributes": {"s15.case_id": "dm001"}}]
    check_no_text(clean, texts)
    leaked = [{"name": "chat", "attributes": {"s15.error_kind": "I would like a cheap"}}]
    with pytest.raises(TraceContentError, match="case text"):
        check_no_text(leaked, texts)
    with pytest.raises(TraceContentError, match="carries"):
        check_no_text([{"name": "chat", "attributes": {"gen_ai.output.messages": "x"}}], [])
    assert read_spans(Path("does-not-exist.jsonl")) == []


def test_ledger_refuses_past_cap_and_records(tmp_path: Path) -> None:
    led = Ledger(tmp_path / "ledger.jsonl", {"api": 0.01, "gpu": 1.0})
    r = led.reserve("api", 0.006)
    with pytest.raises(CapError, match="pass the cap"):
        led.reserve("api", 0.005)
    led.settle("api", r, 0.002, step="t")
    assert led.spent("api") == 2000
    assert led.reserve("api", 0.008) == 8000
    with pytest.raises(CapError, match="no cap"):
        led.reserve("tpu", 0.1)
    with pytest.raises(CapError, match="positive"):
        led.reserve("api", 0)
    rows = [json.loads(x) for x in (tmp_path / "ledger.jsonl").read_text().splitlines()]
    assert rows[0]["micros"] == 2000


def test_ledger_cap_cannot_exceed_owner_cap(tmp_path: Path) -> None:
    with pytest.raises(CapError, match="above the owner's"):
        Ledger(tmp_path / "l.jsonl", {"api": 2.01, "gpu": 20.0})
    assert to_micros(0.0000001) == 1  # rounded up


def test_costs() -> None:
    price = costs.ApiPrice(0.10, 0.50)
    assert costs.api_cost(1_000_000, 1_000_000, price) == pytest.approx(0.60)
    assert costs.per_thousand(0.5, 1000) == pytest.approx(0.5)
    assert costs.self_hosted_per_thousand(0.69, 1380) == pytest.approx(0.5)
    assert costs.monthly_requests(300, 2) == 18_000
    assert costs.busiest_hour(300, 2) == pytest.approx(240)
    assert costs.servers_needed(240, 100) == 3 and costs.servers_needed(1, 100) == 1
    assert costs.self_hosted_monthly(300, 2, 0.5, 1000) == pytest.approx(365.0)
    assert costs.api_monthly(300, 2, 0.0001) == pytest.approx(1.8)
    assert costs.twelve_month_total(5.0, 10.0) == 125.0
    assert costs.break_even_monthly_requests(0.5, 0.0001) == pytest.approx(3_650_000)
    for bad in (
        lambda: costs.per_thousand(1, 0),
        lambda: costs.servers_needed(1, 0),
        lambda: costs.self_hosted_per_thousand(1, 0),
        lambda: costs.break_even_monthly_requests(1, 0),
    ):
        with pytest.raises(ValueError):
            bad()
    assert "volume" in costs.ASSUMPTIONS


def test_tracking_run_json(tmp_path: Path) -> None:
    run = Run("r1", "A", "eval", params={"k": 1}, metrics={"jem": 0.5})
    path = run.finish(tmp_path / "r1", tmp_path)
    data = json.loads(path.read_text())
    assert data["tags"]["config_sha256"] == config_hash({"k": 1})
    assert data["ended"] and data["tags"]["git_commit"]
