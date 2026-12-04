# ADR 0013: The pod runs a self-checking job; files move over one token-protected port

- **Status:** Accepted (2026-12-04, decided while owner away)
- **Context:** ADR 0009 puts training and the B/C evaluations on the pod, with no network volume and no RunPod key
  inside it. Results must come back, M5 needs M4's adapters, and the pod must use exactly the registered data.
  Stage 11 found that a pod's own log is the only reliable way to see why it failed (D-017).
- **Decision:**
  - The pod's entrypoint is a bash wrapper (`src/s15/pod/job.py`) that writes host facts, clones this public repo at
    one commit (checked), installs `requirements-pod.txt` with the image's torch, transformers and vLLM held fixed,
    and runs `scripts/pod_job.py`.
  - The job fetches the pinned public sources, rebuilds every case set and **refuses unless the rebuild equals the
    committed manifest and seal byte for byte**. Held-out cases appear only in the `m5` task, as answers sent back;
    scoring is on the laptop, once.
  - A standard-library file server on port 8000 serves `status`, logs and `results.tgz` only to requests with the
    session's token (`S15_POD_TOKEN`, generated with `set_env_secret.ps1 -Generate`), and accepts `PUT /in/<name>`
    for M5's adapters, which the job checks against M4's recorded SHA-256.
  - Large weights (merged model, GGUF) stay on the pod; their SHA-256 come back. They can be rebuilt from the adapter
    and the pins.
  - The laptop extracts archives with a safe extractor (plain files only, nothing outside the destination); M5's
    archive goes to the private store, never the public tree.
  - **Secure Cloud evidence:** Stage 11's pods never reported `cloudType`. A pod is kept only if it reports
    `SECURE`, or reports nothing and its own hourly price equals the listed Secure Cloud price; otherwise it is
    deleted at once. The evidence is written into the session record.
- **Trade-off:** the token travels in the pod's environment (it protects only this session's files and is rotated
  with `-Off`); RunPod's proxy is the transport, so a very large archive could time out (kept small by design).
- **Result:** tested against a fake `runpodctl` and an in-memory server (no network): every guard has a planted bug
  that a test catches (ADR 0014).
