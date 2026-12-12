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
| 2026-12-06 | M4 session 1, `m4s1` (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `jr80elq8sbezwv`; ADR 0019): data, B0 and B5 dev ×2, B0 throughput, train C13 (810 steps); job done in 2.32 h; adapter `c13.tgz` fetched and checked before teardown. About 9 of the billed minutes were my teardown command waiting on a wrong check (verification row 72) | GPU | owner, 2026-12-06 (decision H: ≤ 4 h, ≤ $2.76) | $2.28 planned, $2.76 worst case | $1.7373 (2026-12-06 21:37:36 – 2026-12-07 00:08:40 UTC) | $3.4963 | $0.1335 |
| 2026-12-08 | M4 session 2a, `m4s2a` (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `0rh7mjketh4p5w`): data, train C42 (810 steps); job done 19:56:23; adapter `c42.tgz` fetched and checked before teardown | GPU | owner, 2026-12-08 (≤ 4 h, ≤ $2.76) | $1.77 planned, $2.76 worst case | $1.3546 (17:59:46–19:57:33 UTC) | $4.8509 | $0.1335 |
| 2026-12-08 | M4 session 2b, `m4s2b` (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `rvtsiganzsa4bo`), started only after 2a's proof and hash check: data, train C1234 (810 steps); job done 21:51:49; adapter `c1234.tgz` fetched and checked before teardown | GPU | owner, 2026-12-08 (≤ 4 h, ≤ $2.76) | $1.77 planned, $2.76 worst case | $1.3178 (19:58:37–21:53:12 UTC) | $6.1687 | $0.1335 |
| 2026-12-09 | M4 session 3, `m4s3` (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `78ikhvgh0ajfwo`): data, inputs (3 adapters), C13 and C42 dev eval done, C1234 under way, then **the laptop slept and hibernated** (04:41–14:46, verification row 87); no results came back; the pod was gone by 14:47 (probably its in-pod deadline, 08:03) | GPU | owner, 2026-12-08 (decision K: ≤ 4 h, ≤ $2.76; stop above a $1.50 estimate) | $1.16 planned, $2.76 worst case | $7.3528 charged in the ledger at first (create 04:08:12 to the watchdog's `down` at 14:47:34), because nothing on the laptop showed when the pod stopped | $13.5215 | $0.1335 |
| 2026-12-09 | Session 3 billed (owner, from RunPod's Billing Explorer): **$2.71** on 2026-12-09 ($2.667 GPU + $0.043 storage), session 3 only; 2026-12-08's $2.715 matches 2a + 2b. $2.667 at $0.69/h is **about 3.9 h of GPU**, the time from the create (04:08:12) to the in-pod deadline (08:03:12, 3.92 h), not the 10.7 h to 14:47: **the in-pod deadline ended the pod**. Ledger entry `m4s3-billing` (−$4.6428) replaces the estimate with the bill | GPU | owner, 2026-12-09 | | **$2.71 actual for session 3** | $8.8787 | $0.1335 |
| 2026-12-09 | M4 session 3 re-run, `m4s3r` (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `uu8yyiux3lhnob`, commit `16cb308`): data step done in 22.7 s; then the job waited 1 h for the three adapters, which **I never pushed** (my error, verification row 95), and failed (`input c1234.tgz was not uploaded`); `wait` saved the logs, fetched and tore down. No results | GPU | owner, 2026-12-09 (≤ 2.5 h, ≤ $1.75, from the reserve) | $1.16 planned, $1.73 worst case | $0.7065 (ledger: 18:38:31–19:39:57 UTC); RunPod's billing page is the record | $9.5852 | $0.1335 |
| 2026-12-09 | M4 session 3 second re-run, `m4s3r2` (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `j3bllfobsnxxdv`, commit `278cde4`, decision M): `up` pushed the three adapters itself; data, inputs, **C13, C42 and C1234 dev eval, C13 throughput and the merge to Q4_K_M done** (00:13 UTC); then arm D's CUDA build failed its all-layers-on-GPU check, the registered CPU fallback answered 2 of 10 cases in 1.6 h (8 timed out at 600 s), and the in-pod deadline stopped the job (01:52:55). `wait` saved, fetched and tore down. Arm D not measured (verification rows 98–99) | GPU | owner, 2026-12-09 (decision M: ≤ 2.5 h, ≤ $1.75) | $1.16 planned, $1.73 worst case | $1.5780 (ledger: 23:35:55 – 01:53:08 UTC); RunPod's billing page is the record | $11.1632 | $0.1335 |
| 2026-12-10 | Arm-D-only session, first try `m4s3d`: RunPod refused the create ("no longer any instances available"); no pod existed. `down` recorded the 2 s between the watchdog's start and the refusal at the listed price (an overcount kept, the ledger never hides spend); proof 0 pods | GPU | owner, 2026-12-10 (decision N: one L4 Secure Cloud, ≤ 1 h, ≤ $0.69) | — | $0.0004 (ledger estimate; no pod billed) | $11.1636 | $0.1335 |
| 2026-12-10 | Arm-D-only session `m4s3d-2` (NVIDIA L4 Secure Cloud, $0.69/h listed; pod `f92jors1lrz0as`, commit `5d7edbb`, decision N), started when the L4 was listed again (11 min later; a $0 listing check every 10 min): `up` pushed the three adapters; data, inputs, merge C13 to Q4_K_M, **arm D dev on the CUDA build** (load check: 37/37 layers offloaded, CUDA0 buffers 2376 of 2680 MiB), **D latency on 4 CPU threads** (100 requests); job exit 0 at 21:54:38; fetched, torn down, proof 0 pods (verification row 102) | GPU | owner, 2026-12-10 (decision N: one L4 Secure Cloud, ≤ 1 h, ≤ $0.69) | $0.46 planned, $0.69 worst case | $0.2001 (ledger: 21:37:56 – 21:55:19 UTC); RunPod's billing page is the record | $11.3637 | $0.1335 |

## Planned (estimates, not approved)

| Milestone | What | Estimate | Cap |
|---|---|---|---|
| M3 | Arm A on dev: (300 + 30 + 48 + 60) cases × 3 runs ≈ 1,300 calls × about 600 input and 60 output tokens | about $0.12 | $0.50 |
| M4a | Probe: one L4 session, at most 1 h (`pod.py up --task probe`): host facts, data rebuild check, base vLLM on 5 cases, 2 training steps on the real model (measures memory and tokens per second), LoRA serving, merge. Turns the M4 estimate into a measured one. Counts inside M4's $8 | about $0.40–0.70 | 1 h × listed price |
| M4 | In 4 sessions (ADR 0019). Sessions 1, 2a and 2b done ($4.4097). Session 3 lost (laptop asleep), billed $2.71. Re-run `m4s3r` (approved 2026-12-09, ≤ 2.5 h, ≤ $1.75, from the reserve) failed: I did not push the adapters; $0.7065. Another re-run approved (owner, decision M, 2026-12-09): one L4 Secure Cloud, ≤ 2.5 h, ≤ $1.75, only after the $0 fix (ADR 0022) is merged on green; if it fails for any reason, stop (no retries without the owner). That re-run, `m4s3r2`, measured C dev ×3, C throughput and the merge, but not arm D (CUDA check failed, CPU fallback too slow); $1.5780. M4 so far **$9.4042**; stopped for the owner. Arm-D-only session `m4s3d` approved (owner, decision N, 2026-12-10): one L4 Secure Cloud, ≤ 1 h, ≤ $0.69, after the $0 fix (ADR 0023) is merged on green. First create refused (no stock, $0.0004 recorded); `m4s3d-2` measured arm D dev and latency, $0.2001. **M4 done: $9.6047** of $10.27 | about $0.46 planned (about 40 min; arm D's latency on 4 CPU cores, 100 cases, is the unmeasured part: 10–16 s a case assumed) | **$10.27** (third amendment) |
| M5 | Held-out once: A (API, 3 runs, 840 calls), B5/C ×3/D (GPU, one L4 session). Plan with formulas: `docs/m5-plan.md` (2026-12-10); **approved by the owner 2026-12-11** (API stop amended to $0.30, below) | about $0.60 GPU (worst $1.04 at ≤ 1.5 h), $0.09 API (worst $0.2979 by the run script's byte-count guard) | $4 GPU, $0.50 API (registered); approved: $1.04 GPU, **$0.30 API** |
| Reserve | Re-runs of killed or flagged sessions only | | GPU **$4.85** (was $8; $1.75, $0.71 and $0.69 moved to M4), API $1 |

**Amendment to the M4 cap (owner, 2026-12-09).** Session 3 was lost because the laptop slept and hibernated
(verification rows 86–88), so its work must run again. The owner approved one re-run, ≤ 2.5 h and ≤ $1.75, paid
from the GPU reserve for re-runs of killed sessions. The M4 cap rises from $8 to **$8.87** ($7.1197 spent + $1.75),
and the reserve falls from $8 to $6.25. The GPU total cap stays **$20**: after the re-run's worst case, GPU spend is
at most $8.8787 + $1.75 = **$10.63**.

**Second amendment to the M4 cap (owner, decision M, 2026-12-09).** The re-run `m4s3r` failed because I never pushed
its adapters (verification rows 94–95), so session 3's work is still undone. After the $0 fix (ADR 0022), the owner
approved one more re-run: one L4 Secure Cloud, ≤ 2.5 h, ≤ $1.75. The M4 cap rises from $8.87 to **$9.58** ($7.8262
spent + $1.75); the reserve falls to $5.54. GPU total must stay at or under **$11.34** of $20 ($9.5852 + $1.75). If
this re-run fails for any reason, it stops there: no retry without the owner.

**Third amendment to the M4 cap (owner, decision N, 2026-12-10).** The re-run `m4s3r2` measured C's dev runs, C's
throughput and the merge, but not arm D (verification rows 98–99), so arm D's dev run and latency are still undone.
After the $0 fix (ADR 0023), the owner approved one arm-D-only session, `m4s3d`: one L4 Secure Cloud, ≤ 1 h,
≤ $0.69. The M4 cap rises from $9.58 to **$10.27** ($9.58 + $0.69, from the reserve); the reserve falls from $5.54 to
$4.85. GPU total must stay at or under **$11.85** of $20 ($11.1632 + $0.69). If arm D fails again, it stops there: no
more GPU without the owner.

**Amendment to M5's API stop (owner, 2026-12-11, before any held-out call).** The approved plan gave arm A a $0.25
hard stop. Its dry run (`run_arm.py --run-id m5-A --heldout --runs 3 --budget-usd 0.25 --dry-run`) printed a worst
case of **$0.2979** for the 840 calls, so the real run would have been refused before any call. The guard counts one
token per prompt **byte**, plus 50 per message and the full answer cap: a deliberate upper bound about 3–4× the real
token count. The plan's $0.14 worst case was token-based and too low. The owner approved option (a): arm A's hard stop
is **$0.30**, the guard's own bound, with no code change. Expected spend stays about $0.09; the API total stays at or
under **$0.43** of $2 ($0.1335 + $0.30).
