# ADR 0024: Arm D's CPU latency is reported warm, with the cache stated and the cold request shown once

- **Status:** Accepted (2026-12-10, owner decision O, after session `m4s3d-2` measured arm D)
- **Context:** arm D's latency step (amendment 002 §5: the pod's CPU, CPU build, 4 threads, the first 100 dev main
  cases, one request at a time) measured p50 1.47 s and p95 2.09 s. The plan had assumed 10–16 s a case. The kept
  server log (`results/pod/m4s3d-2/logs/llama-d-latency.log`) shows why: `llama-server` reuses the cached prompt
  prefix by default. The system prompt (about 360 tokens) is the same for every request, so 99 of the 100 requests
  evaluated only 9–30 new prompt tokens (median 19). The first request had nothing cached: 382 prompt tokens in
  4.40 s and 25 output tokens in 1.09 s, 5.5 s in all. Nothing registered says the cache should be on or off.
- **Decision (owner, 2026-12-10):**
  - The result is the **warm** number: p50 **1.47 s**, p95 **2.09 s**, pod CPU, 4 threads, prompt cache on
    (llama-server's default). That is how a deployment with one fixed system prompt would run.
  - The cache is stated plainly wherever the number appears.
  - The one cold request (**5.5 s**) is shown beside it, labelled "single sample, not a percentile".
  - Arm D's **injection resistance (17/30 on dev)** is shown next to its accuracy wherever its accuracy is shown,
    compared with every other arm. On dev, the fine-tuned arms resist injection about as often as the untuned model,
    and much less often than arm A (90/90).
- **Trade-off:** the warm number is the honest production figure, but it is not a cold-start figure. A first request
  after a restart, or one with a different system prompt, pays the full prompt cost. One cold sample cannot give a
  percentile.
- **Roadmap:** a proper cold-latency measurement, for example the same 100 cases with `cache_prompt: false` on each
  request, or a server restart between requests. It would need a session or a runner with the weights, so it needs
  the owner's approval.
- **Result:** README Results, verification rows 102–103.
