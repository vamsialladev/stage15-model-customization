# M4 plan: time and cost, extrapolated from probe-3c

> A plan, not a result. **M4 is not approved.** Computed by `s15.pod.m4plan.estimate` (tested in
> `tests/test_m4plan.py`) from the probe-3c slice (`results/pod/probe-3c/summary.json`), 2026-12-06.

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

**Out-of-memory warning in the dev-loss pass.** `eval_loss` runs the model without `torch.no_grad()`, so it keeps an
autograd graph for the LoRA weights. The allocator logged a failed 2.2 GB allocation with 0.94 GB free and then
recovered; the pass completed. M4's training runs the same pass over all 809 train-dev rows after each epoch, so this
is a real risk to M4 (decision H). Without the graph the pass should also be faster, so the dev-pass time below is on
the slow side.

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

## Still unknown

- vLLM start-up and time per request on this pod (base and with 3 LoRA adapters): assumed, never run on a pod.
- Arm D: llama.cpp downloads, merge, GGUF conversion and quantize times; quality run on the CUDA build; latency on 4
  pinned CPU cores: assumed, never run on a pod.
- The dev-loss pass after the `no_grad` fix (expected faster and smaller; not measured).
- Whether the L4 is available for a session of about 10 hours, and the laptop watchdog for that long.
- Boot time varies with the image cache: 22 s in probe-3c, about 7.5 min in probe-3b.
