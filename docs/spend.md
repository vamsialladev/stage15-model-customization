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

## Planned (estimates, not approved)

| Milestone | What | Estimate | Cap |
|---|---|---|---|
| M3 | Arm A on dev: (300 + 30 + 48 + 60) cases × 3 runs ≈ 1,300 calls × about 600 input and 60 output tokens | about $0.12 | $0.50 |
| M4a | Probe: one L4 session, at most 1 h (`pod.py up --task probe`): host facts, data rebuild check, base vLLM on 5 cases, 2 training steps on the real model (measures memory and tokens per second), LoRA serving, merge. Turns the M4 estimate into a measured one. Counts inside M4's $8 | about $0.40–0.70 | 1 h × listed price |
| M4 | One L4 session: B0/B5 dev, 3 LoRA trainings, C dev, D build. About 3–4 h at about $0.69/h (Stage 11's listed L4 price; re-read on the day) | about $2.50–3 | $8 |
| M5 | Held-out once: A (API), B*/C (GPU), D | about $1 GPU, $0.05 API | $4 GPU, $0.50 API |
| Reserve | Re-runs of killed or flagged sessions only | | GPU $8, API $1 |
