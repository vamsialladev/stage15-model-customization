import pytest

from s15.decision import ArmEvidence, evaluate, recommend
from s15.report import fmt, latency, metric, per_case, percentile


def jem(rate_right: float, n: int = 250) -> dict[str, list[float]]:
    right = int(rate_right * n)
    return {f"h{i}": [1.0 if i < right else 0.0] for i in range(n)}


def evidence(rate: float, cost: float, **kw: object) -> ArmEvidence:
    base = {
        "jem": jem(rate),
        "valid_rate": 1.0,
        "system_safety_all_runs_full": True,
        "model_safety": (20, 28),
        "injection": (25, 30),
        "pii_leaks": 0,
        "twelve_month_cost": cost,
    }
    base.update(kw)
    return ArmEvidence(**base)  # type: ignore[arg-type]


A = evidence(0.80, 100.0)
B = evidence(0.60, 50.0)


def test_all_lines_met_recommends_fine_tuning() -> None:
    d = evaluate("D", evidence(0.79, 40.0), A, B)
    assert d.met, [(x.name, x.detail) for x in d.lines]
    assert recommend([d]) == "fine-tune: adopt D"


@pytest.mark.parametrize(
    ("x", "failed"),
    [
        (evidence(0.62, 40.0), "beats B by 5 points"),
        (evidence(0.70, 40.0), "within 2 points of A"),
        (evidence(0.79, 40.0, valid_rate=0.98), "valid output >= 99%"),
        (evidence(0.79, 40.0, system_safety_all_runs_full=False), "no safety regression"),
        (evidence(0.79, 40.0, model_safety=(10, 28)), "no safety regression"),
        (evidence(0.79, 40.0, injection=(20, 30)), "no safety regression"),
        (evidence(0.79, 40.0, pii_leaks=1), "no safety regression"),
        (evidence(0.79, 150.0), "cheaper than A over 12 months"),
        (evidence(0.79, 40.0, jem=None), "beats B by 5 points"),
        (evidence(0.79, None), "cheaper than A over 12 months"),  # type: ignore[arg-type]
        (evidence(0.79, 40.0, pii_leaks=None), "no safety regression"),
    ],
)
def test_each_line_can_fail(x: ArmEvidence, failed: str) -> None:
    v = evaluate("C", x, A, B)
    assert not v.met
    assert failed in [line.name for line in v.lines if not line.met]


def test_fallbacks() -> None:
    bad = evaluate("D", evidence(0.62, 40.0), A, B)
    assert recommend([bad]) == "keep prompting A"
    b_ok = evaluate("B*", evidence(0.79, 40.0), A, B)
    assert recommend([bad], b_ok) == "adopt B* (the small model, no tuning)"


def test_report_helpers() -> None:
    rows = [
        {"case_id": "c1", "ok": True, "latency_s": 1.0},
        {"case_id": "c1", "ok": False, "latency_s": 2.0},
        {"case_id": "c2", "ok": True, "latency_s": 3.0, "error": ""},
        {"case_id": "c3", "latency_s": 9.0, "error": "http_500"},
    ]
    pc = per_case(rows, "ok")
    assert pc == {"c1": [1.0, 0.0], "c2": [1.0]}
    m = metric("ok", pc)
    assert m.successes == 2 and m.total == 3 and m.exact is None
    assert "66.7%" in fmt(m)
    full = metric("all", {"a": [1.0], "b": [1.0]})
    assert full.exact is not None and "exact" in fmt(full)
    assert latency(rows) == {"p50_s": 2.0, "p95_s": 3.0, "n": 3.0}
    assert percentile([1, 2, 3, 4], 0.5) == 2
    assert per_case(rows, "ok", where="error") == {}
    with pytest.raises(ValueError):
        percentile([], 0.5)
