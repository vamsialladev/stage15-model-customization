# ADR 0016: A pod create that hangs is refused, cleaned up and never prints the command line

- **Status:** Accepted (2026-12-05, after the first probe attempt)
- **Context:** in probe-1 (2026-12-05, NVIDIA L4, Secure Cloud), `runpodctl pod create --wait-for running
  --wait-timeout 20m` did not return within 25 minutes. Python's `TimeoutExpired` escaped `Ctl.run`, with three
  results:
  - the failed-create cleanup never ran;
  - the laptop watchdog never started, because it started only after a successful create;
  - the exception's text printed the whole command line, including the pod file token in `--env`, to a local
    output file.

  The session was torn down by hand 31 minutes after it started. `down` deleted by name, and the proof showed 0 pods
  and 0 network volumes. The ledger charges the whole span ($0.3583) because nothing shows whether a pod ever ran.
  The token was replaced before any further session.
- **Decision:**
  - `Ctl.run` turns a timeout into a `Refused` with only the subcommand and the limit (`from None`, so no chained
    text), and the default limit is 180 s.
  - `pod create` no longer waits (`--wait-for` removed): it returns the pod, and `pod.py wait` polls the pod and the
    job's status with its own bounded loop.
  - The record's deadline is written, and the watchdog started, **before** the create.
  - A failed or hung create runs the normal `down`, which deletes by name, records what it deleted
    (`deleted_at_down`, safe fields only) and writes the teardown proof.
- **Trade-off:** the token still travels on `runpodctl`'s command line, because that is how `pod create` takes the
  pod's environment. It is visible to local process listings on the laptop for the length of the call. It is a
  per-stage file token for the pod's own results, not an account key.
- **Proofs:** two planted bugs: a hung call that escapes unmasked, and a watchdog that starts after the create. The
  failed-create proof now targets the new cleanup path. 45 of 45 planted bugs are caught.
