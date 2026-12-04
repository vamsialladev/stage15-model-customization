# ADR 0008: Experiment tracking as logged JSON, not an MLflow server

- **Status:** Accepted (2026-12-04)
- **Decision:** every run writes `results/runs/<run id>/run.json`: run id, arm, git commit, config SHA-256, seeds,
  data manifest hashes, hardware, start and end times, metrics, cost ledger rows, and pointers to the raw answers.
  Training runs add the loss curve and the adapter's SHA-256. A small reader builds the comparison tables and the
  explorer from these files only.
- **Why:** files in git are the audit trail the other stages already use; no server to host; reviewers can read them
  on GitHub; the explorer and the case study can link a number to its file ("Source" buttons).
- **Trade-off:** no MLflow UI. The JSON follows MLflow's run/param/metric split so an import later is mechanical.
