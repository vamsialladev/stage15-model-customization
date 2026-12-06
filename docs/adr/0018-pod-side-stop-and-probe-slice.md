# ADR 0018: The pod stops its own job before the deadline, the probe measures a slice, and `wait` keeps logs

- **Status:** Accepted (2026-12-06, owner decision G after probe-3b)
- **Context:** probe-3b reached the pod, set up in about 7.5 minutes and started the job. The job was still in phase
  `job` when the in-pod deadline deleted the pod 55 minutes after the create. `pod.py wait` then crashed on
  `runpodctl pod get ... pod not found`, so no log was saved and nobody knows which step was slow. The probe also
  ran the whole smoke job (serving, tiny training, arm D), so a slow step anywhere used up the hour.
- **Decision:**
  - **Pod-side stop.** At the in-pod deadline minus **8 minutes** the pod's file server stops the job (and any vLLM or
    llama.cpp server), adds a `stopped` entry to the job's live `out/summary.json` (step times, slice step times,
    tokens per second, peak GPU memory), packs `results.tgz` and waits up to **5 minutes** for the laptop to fetch
    it. A fetch after the stop ends the wait early. Then the pod deletes itself (ADR 0015). The wrapper sees a stop
    mark and no longer writes its own status or archive over the server's. The laptop watchdog stays the backstop.
    Times: create + 55 min = in-pod deadline; the stop at 47 min; the delete by 52 min; the watchdog at 60 min.
  - **Probe = measurement.** `--task probe` runs the data step, then one **slice** of the registered LoRA config (the
    only registered config; seed 13) on the full training set: **50 optimizer steps or 10 minutes, whichever comes
    first**, then one timed dev-loss pass over **160** train-dev rows. Each step's time, tokens and peak memory go to
    `job.log` as it ends and to `summary.json`. Nothing is saved as a model and no number is a result. The values
    were declared in `src/s15/pod/steps.py` before probe-3c ran.
  - **`wait` keeps logs.** While the job runs, `wait` saves a masked copy of `info.txt`, `setup.log`, `pip.log`,
    `job.log` and `summary.json` every **5 minutes**. If `runpodctl` says the pod is **not found**, the pod is gone:
    `wait` runs the normal `down` (which deletes anything left by name and records the cost) and the teardown proof
    (0 pods, 0 network volumes), exit code 13. Any other refusal is still an error, never read as "gone".
    `down` treats a "not found" delete as the pod having deleted itself meanwhile; the proof decides.
- **Trade-off:** the stop costs the last 8 minutes of a session's job time. A copy of the logs can be up to 5
  minutes old when a pod vanishes. A slice of 50 steps measures steady training speed but not vLLM serving, arm D's
  build or evaluation times; those stay assumptions in the M4 plan. Amendment 002 (pinned, unchanged) describes a
  probe that also smoke-tested serving and arm D on both llama.cpp builds; owner decision G replaces that probe
  with the slice. What M4 registers is unchanged; serving and arm D are first run in M4 itself.
- **Proofs:** the server's deadline path runs in a test with an already-passed stop time: it stops the job, keeps the
  job's numbers in the summary, adds `stopped`, packs after stopping, waits, then deletes; a fetch after the stop
  deletes early. A bash test (CI, ubuntu) shows the wrapper leaves the server's status and archive alone after the
  stop mark. `wait` tests: a copy every 5 minutes; "not found" proves the teardown; a volume left fails the proof;
  another refusal is not "gone"; `down` survives a pod that deleted itself. The slice rule is a pure function with
  its own test; the smoke test runs `measure` on a tiny model. Eleven more planted bugs (65 in all).
