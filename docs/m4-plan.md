# M4 plan: time and cost, extrapolated from probe-3c

> A plan, not a result. Sessions 1, 2a and 2b were approved and are done; session 3 was lost; its first re-run
> failed (my error) and its second measured everything but arm D (2026-12-09). Computed
> by `s15.pod.m4plan.estimate` (tested in `tests/test_m4plan.py`) from the probe-3c slice
> (`results/pod/probe-3c/summary.json`), 2026-12-06; measured sessions below.

## What probe-3c measured (one L4, Secure Cloud, $0.69/h listed)

The registered LoRA config (r 16, alpha 32, micro-batch 8 × grad-accum 2 = 16, max length 512, gradient
checkpointing, bf16), seed 13, on the full training set (6,467 examples, 0 dropped as too long). There is one
registered config, so one config was measured.

| Measure | Value |
|---|---|
| Steps measured | 50 (stopped by the step limit; the 10-minute limit was not reached) |
| Time per optimizer step | mean 7.99 s, median 7.96 s, max 8.32 s (steps 2–50); first step 8.59 s |
| Tokens per step / throughput | 6,508 tokens per step; 814 tokens per second |
| Peak GPU memory | 17.03 GB allocated, 22.46 GB reserved, of 23.66 GB (L4) |
| Dev-loss pass | 21.9 s for 160 train-dev rows, with an out-of-memory warning (see below) |
| Model download and load | 40.0 s (unauthenticated Hugging Face download, 33 s) |
| Example build / encode | 0.9 s / 3.4 s |
| Data step (rebuild and check) | 22.5 s |
| Boot and setup | 22 s (container up 4 s after the create; git installed, clone, pip). Probe-3b's was about 7.5 min (image pull); the plan uses 7.5 min |

**Out-of-memory warning in the dev-loss pass.**
- The allocator logged a failed 2.2 GB allocation (one micro-batch's float32 logits) with 0.94 GB free. It then
  freed its cache, retried, and the pass completed.
- **Correction (verification row 69):** I first wrote that `eval_loss` runs without `torch.no_grad()`. It does not:
  it has run under `@torch.no_grad()` and `model.eval()` since PR #3. The cause was a fragmented allocator cache,
  with 22.5 GB reserved.
- Decision H's fix releases the unused cache before each dev pass, and a test now proves the pass keeps nothing for
  backward. The dev-pass time below is unchanged by this.

## Formula

```text
train per seed = build + load + encode + first step + (epochs × steps per epoch − 1) × mean step
                 + epochs × dev pass × (809 / 160) + adapter save (assumed 30 s)
M4 = boot and setup + data + 3 × train per seed
     + vLLM starts × start time + B and C eval requests × time per request
     + throughput steps + merge and quantize + D eval + D latency
planned hours = M4 × (1 + 30%);  planned cost = planned hours × $0.69
```

Training per seed: 0.9 + 40.0 + 3.4 + 8.6 + 809 × 7.99 + 2 × 21.9 × 809 / 160 + 30 ≈ 6,770 s = **1.88 h**
(810 steps = 2 epochs × 405).

## Result

| Part | Hours | Source |
|---|---|---|
| Boot and setup | 0.13 | measured (probe-3b, the slower of two) |
| Data | 0.01 | measured |
| Train, 3 seeds | 5.64 | from the slice |
| vLLM starts: 7 × 240 s | 0.47 | assumed |
| B and C eval: 7 runs × 438 requests × 0.6 s | 0.51 | assumed |
| Throughput: 2 × 120 s | 0.07 | assumed |
| Merge, GGUF, quantize | 0.33 | assumed |
| D eval: 438 × 1.0 s + start | 0.14 | assumed |
| D latency: 100 × 5.0 s on 4 CPU cores + start | 0.16 | assumed |
| **Total** | **7.44** | 78% of it measured or from the slice |
| **With 30% margin** | **9.68** | |
| **Planned cost** | **$6.68** | at $0.69/h; M4 cap $8 |

Spend so far: GPU $1.7590 of $20 (probe-3c $0.1108), API $0.1335 of $2. M4 at the planned cost plus M5's GPU cap
($4) would bring GPU to about $12.4 of $20.

## Sessions (owner decision H, ADR 0019)

M4 runs in four sessions of at most 4 hours each, with the 30% margin included. They are cut from the m4 plan in the
registered order. A two-seed session 2 would have taken 5.06 h with the margin, so the owner split it into 2a and 2b,
one seed each (2026-12-06). Session 1 was approved on 2026-12-06 and sessions 2a and 2b on 2026-12-08, each at most
4 h and $2.76; session 3 is not approved. Same formula, per session
(`s15.pod.m4plan.sessions`):

| Session | Steps | Hours | With 30% margin | Planned cost |
|---|---|---|---|---|
| m4s1 | boot, data, B0 dev ×2, B5 dev ×2, B0 throughput, train C13 | 0.13 + 0.01 + 0.13 + 0.29 + 0.10 + 1.88 = 2.54 | 3.30 | $2.28 |
| m4s2a | boot, data, train C42 | 0.13 + 0.01 + 1.88 = 2.01 | 2.62 | $1.80 |
| m4s2b | boot, data, train C1234 | 0.13 + 0.01 + 1.88 = 2.01 | 2.62 | $1.80 |
| m4s3 | boot, data, push 3 adapters, C dev ×3, C throughput, merge, D dev, D latency | 0.13 + 0.01 + 0.10 + 0.20 + 0.22 + 0.10 + 0.33 + 0.14 + 0.16 = 1.38 | 1.79 | $1.24 |
| **M4** | | **7.94** | **10.32** | **$7.12** (cap $8) |

Four sessions add about 0.5 h of boots and data steps over the single-session 7.44 h. Session 3's 0.10 h for the
uploads is an assumption (three 130 MB adapters). After session 1, sessions 2a, 2b and 3 are re-estimated from its
measured numbers. If the total passes the $8 cap, I stop and tell the owner.

## Session 1 measured (2026-12-06, pod `jr80elq8sbezwv`, commit `2e33e8f`)

Job done (exit 0) in 2.32 h. The pod billed 2.52 h, $1.7373: 0.19 h of that came after the job ended (the adapter
fetch, then about 9 minutes my teardown command spent waiting on a wrong check; verification row 72).

| Part | Plan (h) | Measured | Note |
|---|---|---|---|
| Boot and setup | 0.13 (450 s) | 24 s (create to job start) | image cached; probe-3b took about 7.5 min |
| Data | 0.01 | 23.4 s | rebuild equals the committed manifest and seal |
| B0 dev ×2 | 0.21 | 792.0 s (0.22 h) | vLLM start 105 s (first start: includes the model download); 876 requests at 0.778 s |
| B5 dev ×2 | 0.21 | 736.6 s (0.20 h) | vLLM start 45 s; 876 requests at 0.783 s |
| B0 throughput | 0.10 | 161.4 s | start 40 s; 120 requests one at a time 101 s (p50 0.87 s), 8 in flight 14.6 s |
| Train C13 (810 steps) | 1.88 | 6,637 s (1.84 h) | training loop 6,619 s; peak 17.23 GB allocated; dev loss 0.0198 → 0.0161 |
| Adapter fetch | not planned | about 35 s | 122.5 MB, SHA-256 checked (`results/m4/adapters.json`) |
| **Job** | **2.54** | **2.32 h** | |

The CUDA allocator logged 8 failed 2.2 GB requests during training, the same retry as in probe-3c. Each time it
freed its cache and went on; no step failed.

**Re-estimate of the rest**, using the same formula with the measured numbers in place of assumptions:
- vLLM start: 105 s (the slowest start measured).
- Time per request: 0.783 s.
- Throughput step: 121 s.
- One seed's training: 6,637 s.
- Boot: still 450 s (the slower boot seen).
- Arm D, merge and the uploads: still assumptions.

C's vLLM start with three adapters, and its time per request, are taken as equal to the base model's: not measured.

| Session | Hours | With 30% margin | Planned cost | Fits 4 h |
|---|---|---|---|---|
| m4s1 (done) | 2.52 billed | | **$1.7373 actual** | yes |
| m4s2a (train C42) | 1.98 | 2.57 | $1.77 | yes |
| m4s2b (train C1234) | 1.98 | 2.57 | $1.77 | yes |
| m4s3 (C dev, merge, arm D) | 1.29 | 1.68 | $1.16 | yes |
| **M4** | | | **$6.44** (actual + planned) of the $8 cap | |

GPU spend after M4 at this plan: about $8.20 of $20.

## Sessions 2a and 2b measured (2026-12-08, commit `0e1f6a7`)

Both ran the training config of C13 unchanged: the run parameters differ from C13's only in the seed. The one code
change since session 1's commit (`2e33e8f`) is `src/s15/pod/m4plan.py`, which the pod does not run.

| Part | Plan (h) | 2a: C42, pod `0rh7mjketh4p5w` | 2b: C1234, pod `rvtsiganzsa4bo` |
|---|---|---|---|
| Boot and setup | 0.13 (450 s) | about 7 min (reached 19 s after boot, at 18:06:48; created 17:59:46) | 26 s (created 19:58:37, reached 19:59:18) |
| Data | 0.01 | 17.4 s | 10.6 s |
| Train (810 steps) | 1.84 (session 1's 6,637 s) | 6,544 s step, 6,505 s loop (1.82 h) | 6,754 s step, 6,720 s loop (1.88 h) |
| Peak GPU memory | | 17.23 GB allocated | 17.23 GB allocated |
| Dev loss, epoch 1 → 2 | | 0.0207 → 0.0178 | 0.0213 → 0.0166 |
| Allocator out-of-memory retries (about 2.2 GB each, all recovered) | | 8 | 13 |
| Adapter | | `c42.tgz`, 122,476,711 bytes, fetched 19:57:04, SHA-256 equal on pod, record and laptop | `c1234.tgz`, 122,487,135 bytes, fetched 21:52:45, SHA-256 equal on pod, record and laptop |
| Billed | 1.98 (2.57 with margin, $1.77) | 1.96 h, **$1.3546** | 1.91 h, **$1.3178** |

Training time across the three seeds: 6,619 s (C13), 6,505 s (C42), 6,720 s (C1234), a spread of 3%. The allocator
retries were 8, 8 and 13 with the same settings, and no step failed. All three seeds ran with PyTorch's default
allocator (no `PYTORCH_CUDA_ALLOC_CONF` is set anywhere in the repo or the pod's logs), unchanged between seeds, so
the seeds stay comparable. Whether the retries cost time was not measured.

**Re-estimate of session 3** (same inputs as above; it trains nothing, so the training times do not enter): 1.29 h,
1.68 h with the margin, **$1.16** (boot kept at 450 s, the slow case; with the 26 s boot seen in 2b it is 1.53 h,
$1.05). M4: **$4.4097 actual + $1.16 planned = $5.57** of the $8 cap. GPU after M4 at this plan: about $7.33 of $20.

## Session 3 (2026-12-09, pod `78ikhvgh0ajfwo`, commit `b4f90fc`): lost

Measured before the laptop slept (verification rows 86–88): boot about 6 min; data 24.7 s; inputs (3 adapters pushed
and checked) 152 s, against 360 s assumed; C13 dev eval 501 s with vLLM and the 3 adapters up in 130 s and 0.834 s
per request; C42 dev eval 429 s (start 60 s, 0.828 s per request). C's vLLM with adapters runs close to the base
model's assumed 105 s start and 0.783 s per request. Then the laptop slept and hibernated (04:41–14:46 UTC). No
results came back. Merge, arm D, C1234's eval and C's throughput are still unmeasured. RunPod billed **$2.71**
(about 3.9 h of GPU): the in-pod deadline ended the pod (verification row 93). A re-run was approved on 2026-12-09:
one L4, ≤ 2.5 h, ≤ $1.75, from the GPU reserve, with the M4 cap amended to $8.87 (`docs/spend.md`).

The re-run `m4s3r` (pod `uu8yyiux3lhnob`, commit `16cb308`) failed through my error: data step 22.7 s and the pod
answering 8 s after boot, then the job waited 1 h for adapters I never pushed (verification rows 94–95). $0.7065;
nothing measured beyond the data step. Another try needs the owner's approval (handoff decision M).

The second re-run `m4s3r2` (pod `j3bllfobsnxxdv`, commit `278cde4`, decision M; verification rows 98–99), measured
against the 1.29 h plan:

| Step | Measured |
|---|---|
| Boot to the pod answering | 177 s after boot (created 23:35:55, answered 23:44:28 UTC) |
| Data | 22 s |
| Inputs (3 adapters pushed by `up`, checked on the pod) | 142 s |
| C13 / C42 / C1234 dev eval | 502 / 435 / 419 s; vLLM start 130 / 65 / 50 s; 0.836 / 0.831 / 0.830 s a request |
| C13 throughput | 180 s (start 50 s) |
| llama.cpp downloads and checks; merge to GGUF Q4_K_M (2.50 GB) | 21 s; 166 s (step 192 s) |
| Arm D dev | **failed**: CUDA build check found no offload line; the CPU fallback answered 2 of 10 cases in 1.6 h |
| Arm D latency | not reached |

Everything up to the merge took 0.53 h from the job's start, inside the plan. Arm D's quality run is what the plan
could not cover: the CPU fallback was never timed and runs at minutes a case on this pod. $1.5780 (2.29 h).

## Still unknown

- Arm D: quality run on the CUDA build (its offload check failed in `m4s3r2`, cause unknown); the CPU fallback's real
  speed with a sane thread count; latency on 4 pinned CPU cores.
- The full 809-row dev pass on its own: inside the training step, not timed separately.
- Boot time varies with the image cache: 22–24 s in probe-3c and session 1, about 7.5 min in probe-3b.
