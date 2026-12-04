# ADR 0014: Every guard is proven by a planted bug that a test must catch

- **Status:** Accepted (2026-12-04, decided while owner away)
- **Context:** a guard with a test that passes for the wrong reason is worse than no guard: it gives false comfort.
  Stage 12 proved its guards by planting one bug per guard and requiring a test to fail.
- **Decision:** reuse Stage 12's `mutation_proof.py` unchanged in method. `tests/mutations.toml` lists each planted
  bug (the text it replaces must occur exactly once, so a refactor cannot silently skip a proof). The CI job
  "Planted-bug proofs" runs them all, requires every one to be caught, and checks the tree is clean afterwards.
- **Guards covered:** contamination (exact, near-duplicate, training builder); spend caps (API reservation, owner
  ceiling, GPU worst case, sessions still up); seal (hash, single scoring, write-once, held-out only in M5, rebuilt
  data equals the committed data, pinned downloads); teardown (proof, failed create, watchdog); Secure Cloud only
  (reported type, price evidence, the request itself); secrets (no RunPod key in the pod, masked errors, token on
  the file server); output contract; safety scoring (an invalid answer goes to a person); no text on spans;
  pre-registration (registered text and frozen prompts); no network in tests.
- **Found while writing it:** the network-guard test accepted any `OSError`, so it would have passed with the guard
  removed (a real connection times out with an `OSError`). It now requires the guard's own error, with a 2 s timeout.
- **Trade-off:** about ten minutes of CI per run; worth it for proofs that do not go stale.
