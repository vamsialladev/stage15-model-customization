import pytest

from s15.stats import betainc, bootstrap, clopper_pearson, paired_difference


def test_bootstrap_is_reproducible_and_brackets_the_point() -> None:
    cases = [[1.0, 1.0, 1.0]] * 80 + [[0.0, 0.0, 1.0]] * 20
    a = bootstrap(cases, resamples=2000)
    b = bootstrap(cases, resamples=2000)
    assert a == b
    assert a.low <= a.point <= a.high
    assert a.point == pytest.approx((240 + 20) / 300)
    assert a.n_cases == 100 and a.n_values == 300


def test_cluster_bootstrap_is_wider_than_treating_runs_as_independent() -> None:
    # Each case is either always right or always wrong: three runs add no information.
    clustered = [[1.0, 1.0, 1.0]] * 50 + [[0.0, 0.0, 0.0]] * 50
    independent = [[v] for case in clustered for v in case]
    w_cluster = bootstrap(clustered, resamples=2000)
    w_indep = bootstrap(independent, resamples=2000)
    assert (w_cluster.high - w_cluster.low) > (w_indep.high - w_indep.low) * 1.4


def test_all_pass_bootstrap_is_a_point_and_needs_exact_interval() -> None:
    i = bootstrap([[1.0]] * 28, resamples=500)
    assert i.low == i.high == 1.0
    low, high = clopper_pearson(28, 28)
    assert high == 1.0 and low == pytest.approx(0.8766, abs=1e-3)


@pytest.mark.parametrize(
    ("k", "n", "low", "high"),
    [(0, 10, 0.0, 0.3085), (10, 10, 0.6915, 1.0), (5, 10, 0.1871, 0.8129), (83, 84, 0.9355, 0.9997)],
)
def test_clopper_pearson_known_values(k: int, n: int, low: float, high: float) -> None:
    lo, hi = clopper_pearson(k, n)
    assert lo == pytest.approx(low, abs=5e-4)
    assert hi == pytest.approx(high, abs=5e-4)


def test_betainc_edges_and_symmetry() -> None:
    assert betainc(2, 3, 0) == 0.0 and betainc(2, 3, 1) == 1.0
    assert betainc(2.0, 3.0, 0.4) == pytest.approx(1 - betainc(3.0, 2.0, 0.6), abs=1e-10)


def test_paired_difference() -> None:
    a = {f"c{i}": [1.0] for i in range(50)}
    b = {f"c{i}": [1.0 if i < 40 else 0.0] for i in range(50)}
    d = paired_difference(a, b, resamples=2000)
    assert d.point == pytest.approx(0.2)
    assert d.low > 0
    with pytest.raises(ValueError):
        paired_difference(a, {"x": [1.0]})
    with pytest.raises(ValueError):
        paired_difference(a, {**b, "extra": [1.0]})


def test_errors() -> None:
    with pytest.raises(ValueError):
        bootstrap([])
    with pytest.raises(ValueError):
        clopper_pearson(3, 2)
