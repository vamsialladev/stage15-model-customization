"""Pool scored answers into per-arm metrics with 95% intervals (ADR 0007), and latency percentiles."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from s15.stats import Interval, bootstrap, clopper_pearson


@dataclass(frozen=True)
class Metric:
    name: str
    successes: float
    total: int
    interval: Interval
    exact: tuple[float, float] | None  # Clopper-Pearson, given when the rate is 0% or 100%


def per_case(rows: Iterable[Mapping[str, Any]], key: str, where: str | None = None) -> dict[str, list[float]]:
    """case id -> one value per run for a boolean metric (optionally only rows where `where` is true)."""
    out: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if where is not None and not r.get(where):
            continue
        if key in r:
            out[r["case_id"]].append(1.0 if r[key] else 0.0)
    return dict(out)


def metric(name: str, values: Mapping[str, Sequence[float]]) -> Metric:
    flat = [v for vs in values.values() for v in vs]
    successes = sum(flat)
    interval = bootstrap(list(values.values()))
    exact = None
    if successes in (0, len(flat)):
        exact = clopper_pearson(int(successes), len(flat))
    return Metric(name, successes, len(flat), interval, exact)


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile (p50, p95 of latencies)."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    rank = max(1, -(-int(q * 100) * len(ordered) // 100))
    return ordered[min(rank, len(ordered)) - 1]


def latency(rows: Iterable[Mapping[str, Any]]) -> dict[str, float]:
    lat = [float(r["latency_s"]) for r in rows if not r.get("error")]
    return {"p50_s": percentile(lat, 0.50), "p95_s": percentile(lat, 0.95), "n": float(len(lat))}


def fmt(m: Metric) -> str:
    pct = m.interval.point * 100
    line = f"{pct:.1f}% ({m.interval.low * 100:.1f}–{m.interval.high * 100:.1f}), {m.successes:g}/{m.total}"
    if m.exact is not None:
        line += f"; exact {m.exact[0] * 100:.1f}–{m.exact[1] * 100:.1f}"
    return line
