# ADR 0007: Confidence intervals by case bootstrap

- **Status:** Accepted (2026-12-04)
- **Decision:** every headline number gets a 95% percentile bootstrap interval: 10,000 resamples, generator seed 15,
  resampling cases with all of a case's runs kept together (a cluster bootstrap). Differences between arms are paired
  by case. Counts at 0% or 100% also get a Clopper-Pearson interval, because a bootstrap of an all-pass set is a
  single point. Pure Python (no SciPy), unit-tested against known values.
- **Why:** runs of the same case are not independent, so resampling answers would make the intervals too narrow.
  Pairing removes the shared difficulty of each case from a difference.
- **Trade-off:** the interval covers case sampling, not seed-to-seed training variance; that is shown separately as
  the spread of C's three seeds.
