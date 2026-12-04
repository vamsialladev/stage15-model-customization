"""Confidence intervals (ADR 0007): case bootstrap, paired differences, Clopper-Pearson. Pure Python, no SciPy.

Values are given per case as a list of run values (1.0 / 0.0 for a rate), so a resample keeps every run of a case
together. The point estimate pools all runs of all cases.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

RESAMPLES = 10_000
SEED = 15


@dataclass(frozen=True)
class Interval:
    point: float
    low: float
    high: float
    n_cases: int
    n_values: int


def _pooled(per_case: Sequence[Sequence[float]]) -> float:
    total = sum(len(v) for v in per_case)
    if total == 0:
        raise ValueError("no values")
    return sum(sum(v) for v in per_case) / total


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear interpolation between closest ranks (numpy's default)."""
    if not sorted_values:
        raise ValueError("no values")
    pos = (len(sorted_values) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def bootstrap(
    per_case: Sequence[Sequence[float]], resamples: int = RESAMPLES, seed: int = SEED, level: float = 0.95
) -> Interval:
    """Cluster bootstrap of the pooled mean: cases are resampled with replacement, all their runs kept."""
    cases = [list(v) for v in per_case if len(v) > 0]
    if not cases:
        raise ValueError("no cases")
    point = _pooled(cases)
    rng = random.Random(seed)
    n = len(cases)
    sums = [sum(v) for v in cases]
    counts = [len(v) for v in cases]
    stats: list[float] = []
    population = range(n)
    for _ in range(resamples):
        idx = rng.choices(population, k=n)
        stats.append(sum(map(sums.__getitem__, idx)) / sum(map(counts.__getitem__, idx)))
    stats.sort()
    alpha = (1 - level) / 2
    return Interval(point, _percentile(stats, alpha), _percentile(stats, 1 - alpha), n, sum(counts))


def paired_difference(
    a: Mapping[str, Sequence[float]],
    b: Mapping[str, Sequence[float]],
    resamples: int = RESAMPLES,
    seed: int = SEED,
    level: float = 0.95,
) -> Interval:
    """Bootstrap of mean(a) − mean(b) over the cases both arms answered, each arm's runs averaged per case."""
    common = sorted(set(a) & set(b))
    if not common:
        raise ValueError("no common cases")
    if set(a) != set(b):
        raise ValueError("arms answered different cases; a paired difference needs the same cases")
    diffs = [[sum(a[c]) / len(a[c]) - sum(b[c]) / len(b[c])] for c in common]
    return bootstrap(diffs, resamples, seed, level)


# ---------- Clopper-Pearson (exact binomial) ----------


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Numerical Recipes, modified Lentz)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    front = math.exp(lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _beta_ppf(q: float, a: float, b: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if betainc(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(successes: int, total: int, level: float = 0.95) -> tuple[float, float]:
    if total <= 0 or not 0 <= successes <= total:
        raise ValueError("need 0 <= successes <= total and total > 0")
    alpha = 1 - level
    low = 0.0 if successes == 0 else _beta_ppf(alpha / 2, successes, total - successes + 1)
    high = 1.0 if successes == total else _beta_ppf(1 - alpha / 2, successes + 1, total - successes)
    return low, high
