# Spend

Caps set by the owner (2026-12-04): **GPU $20 total** (RunPod Secure Cloud), **API $2 total**. $0 until each paid
phase is approved. Every paid step needs the owner's approval first, with its estimate and teardown command. The
provider's console is the record of what was charged; this page tracks estimates and receipts.

| Date | Step | Kind | Approved | Estimate | Actual | Running GPU | Running API |
|---|---|---|---|---|---|---|---|
| 2026-12-04 | M0 plan, repos, ADRs | none | n/a | $0 | $0 | $0 | $0 |
| 2026-12-04 | M3 arm A on dev (1,314 calls, `results/runs/m3-A`) | API | owner, 2026-12-04 (≤ $0.50) | $0.12 (worst case $0.4228) | $0.1335 (ledger, from token counts) | $0 | $0.1335 |
| 2026-12-05 | M4a probe-1 (NVIDIA L4 Secure Cloud, $0.69/h listed): `pod create` hung; torn down by hand; no results (ADR 0016) | GPU | owner, 2026-12-04 (≤ 1 h) | $0.40–0.70 | $0.3583 charged in the ledger for the whole 31 min (01:15:31–01:46:40 UTC), because nothing shows whether a pod ran; RunPod's billing page is the record | $0.3583 | $0.1335 |
| 2026-12-05 | M4a probe-2 (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `1278gx5gx7uwr3`): the pod ran, but every request to it got HTTP 403 from Cloudflare at RunPod's proxy; at its in-pod deadline the pod deleted itself | GPU | owner, 2026-12-05 (≤ 1 h, hard cap $0.69) | ≤ $0.69 | $0.6381 (02:48:10–03:43:39 UTC; the pod was gone at 03:43:30) | $0.9964 | $0.1335 |
| 2026-12-05 | M4a probe-3 (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `t447hre7eor1vt`; `httpx` client): the pod answered through the proxy 6 s after boot, but the job failed at its first step (`CLONE_OR_CHECKOUT_FAILED`: the image has no `git`) and the pod was torn down; host facts only, no training or serving numbers | GPU | owner, 2026-12-05 (≤ 1 h, hard cap $0.69) | ≤ $0.69 | $0.0110 (12:44:50–12:45:47 UTC) | $1.0074 | $0.1335 |
| 2026-12-05 | M4a probe-3b (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `m07har0cmekuqv`): reached through the proxy 12 s after boot; setup passed (git installed, clone, pip in ≤ 31 s); the job was still running at the in-pod deadline, and the pod deleted itself; no logs or measurements came back | GPU | owner, 2026-12-05 (≤ 1 h, hard cap $0.69) | ≤ $0.69 | $0.6408 (22:58:59–23:54:42 UTC; gone at 23:53:59) | $1.6482 | $0.1335 |
| 2026-12-06 | M4a probe-3c (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `0uvakq61oljoxj`; the probe slice, ADR 0018): reached 22 s after boot; data step 22.5 s; 50 training steps of the registered config at 7.99 s each, 814 tokens/s, peak 17.0 GB allocated (22.5 GB reserved); job done at 14:32:01; fetched, torn down | GPU | owner, 2026-12-06 (decision G: ≤ 1 h, hard cap $0.69) | ≤ $0.69 | $0.1108 (14:23:23–14:33:01 UTC) | $1.7590 | $0.1335 |

## Planned (estimates, not approved)

| Milestone | What | Estimate | Cap |
|---|---|---|---|
| M3 | Arm A on dev: (300 + 30 + 48 + 60) cases × 3 runs ≈ 1,300 calls × about 600 input and 60 output tokens | about $0.12 | $0.50 |
| M4a | Probe: one L4 session, at most 1 h (`pod.py up --task probe`): host facts, data rebuild check, base vLLM on 5 cases, 2 training steps on the real model (measures memory and tokens per second), LoRA serving, merge. Turns the M4 estimate into a measured one. Counts inside M4's $8 | about $0.40–0.70 | 1 h × listed price |
| M4 | B0/B5 dev, 3 LoRA trainings, C dev, D build and latency. Extrapolated from probe-3c's slice (`docs/m4-plan.md`): 7.44 h, **9.68 h with a 30% margin** at $0.69/h (training alone 5.64 h; serving and arm D assumed). Replaces the earlier 3–4 h guess, which was wrong | **$6.68** planned | $8 |
| M5 | Held-out once: A (API), B*/C (GPU), D | about $1 GPU, $0.05 API | $4 GPU, $0.50 API |
| Reserve | Re-runs of killed or flagged sessions only | | GPU $8, API $1 |
