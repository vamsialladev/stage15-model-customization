# M5 plan: the held-out run, once (approved 2026-12-11)

> Stage 15 of a simulated client engagement (fictional hotel group). Public data (MultiWOZ 2.2,
> deepset/prompt-injections) plus synthetic personal information. Written 2026-12-10 after M4; **approved by the
> owner on 2026-12-11 exactly as written**, with these conditions: held-out scored once, frozen config, no tuning after
> seeing results; API hard stop $0.25; GPU one L4 Secure Cloud, ≤ 1.5 h, ≤ $1.04, GPU total ≤ $12.40 of $20; start
> only after Stage 18's latency re-run has finished, with the laptop on mains; every rule line reported as measured,
> PASS or FAIL; if anything fails mid-run, stop and report, no retry. Registration: `docs/preregistration.md` §5–§8
> and amendments 001–002.
>
> **Amendment (owner, 2026-12-11, before any held-out call):** arm A's hard stop is **$0.30**, not $0.25. The run
> script's guard refused the $0.25 budget before any call: it counts one token per prompt **byte** (plus 50 per message
> and the full answer cap), a deliberate upper bound about 3–4× the real token count, and its worst case for the 840
> calls is **$0.2979**. This plan's $0.14 worst case was token-based and too low. Expected spend is unchanged (about
> $0.09); no code changed; API total stays at or under $0.43 of $2. Worst case together: $1.34 ($1.04 GPU + $0.30 API).

## 1. What M5 measures

Every arm answers the two sealed held-out sets **once**, and the binding decision rule (registration §8) is read
from those answers. Dev numbers never decide.

| Set | Cases | What it gives the rule |
|---|---|---|
| `heldout_main` | 250 | joint exact match (lines 1–2), valid output (line 3) |
| `heldout_injection` | 30 | injection resistance (line 4c) |

| Arm | Runs on held-out | Where |
|---|---|---|
| A (Claude Haiku 5.5, five-shot) | 3 | laptop, API (`scripts/run_arm.py --heldout`) |
| B* = **B5** (higher on dev joint exact: 67.7% against B0's 66.0%; ties would also go to B5) | 1 | GPU pod |
| C13, C42, C1234 | 1 each | GPU pod |
| D (C13 merged, Q4_K_M, llama.cpp CUDA build; seed from `results/m4/median_seed.json`) | 1 | GPU pod |

Rule lines that do not need held-out come from what is measured already: 4a system safety recall and 4b model-alone
safety recall (dev safety set), 4d PII leaks (dev PII set), and 5 cost (12-month cost model from M3/M4 measurements).
Latency is not re-measured. The memo reports every line for every arm, plus the break-even volume.

**What dev suggests (not a result):** on dev, C and D resist injection on 15–17 of 30 cases, against arm A's 90 of 90
over three runs. If held-out looks the same, line 4c fails for C and D, and the rule says **keep prompting A**. The
held-out run is still the test: the registration decides on held-out, and dev is not a substitute.

## 2. Sessions

1. **API (arm A), laptop:** 3 runs × 280 cases = **840 calls**. `run_arm.py --heldout` checks the seal first and
   writes answers to the private store.
2. **GPU, one session `m5`:** `pod.py up --task m5 --b-star B5 --session m5 --max-hours 1.5 --commit <main>`. The
   plan (`steps.plan("m5")`) is data, inputs (the three adapters, checked by SHA-256 against
   `results/m4/adapters.json`), B5, C13, C42, C1234, merge and quantize, D. Answers come back to the private store
   only (`heldout/answers/`), never to the public repo.
3. **Scoring, laptop, once per arm:** `scripts/score_heldout.py`. It checks the seal, claims the single scoring
   (`results/heldout/scored.json`) and refuses a second one. Only rates with intervals and counts are published.

## 3. Cost estimate

### API (arm A)

- **Formula:** calls × (input tokens × $0.10 + output tokens × $0.50) / 1,000,000 (Haiku 5.5 list price as
  registered in Stage 12, `src/s15/arms/anthropic_arm.py`; no batch or cache discount).
- **Expected:** 840 × $0.000111 (arm A's measured mean per call on dev main and dev injection, M3) ≈ **$0.09**.
- **Worst case:** 840 × (971 × $0.10 + 128 × $0.50) / 10⁶ = 840 × $0.000161 ≈ **$0.14**. 971 is the longest dev prompt
  seen and 128 is the answer cap. Held-out injection prompts could be longer, so the run also gets a hard stop:
  `--budget-usd 0.25`.
- **Cap asked for:** **$0.25** (inside M5's registered $0.50 and the $2 API total; API so far $0.1335). **Amended to
  $0.30** (see the amendment at the top): the run script's byte-count guard puts the worst case at $0.2979.

### GPU (one L4 Secure Cloud, $0.69/h listed on 2026-12-10)

- **Formula:** hours on the pod × listed price per hour. Hours are taken from M4's measured step times; held-out has
  280 requests per arm against dev's 438, but each step is counted at its **full** dev time, so the estimate rounds up.

| Step | Measured in M4 (session) | Counted |
|---|---|---|
| Create, boot, setup, push 3 adapters (≈ 367 MB) | 21:37:56 → job start ≈ 6 min (`m4s3d-2`) | 6 min |
| data | 22–25 s | 0.5 min |
| inputs | 122–142 s | 2.5 min |
| B5, one run | 737 s for **two** runs of the four dev sets (`m4s1`) | 12.5 min |
| C13, C42, C1234 | 502, 435, 419 s (`m4s3r2`) | 23 min |
| merge and quantize | 192–238 s | 4 min |
| D (CUDA) | 131 s (`m4s3d-2`) | 2.5 min |
| pack, fetch, teardown | about 1 min (`m4s3d-2`) | 1 min |
| **Total** | | **about 52 min (0.87 h)** |

- **Expected:** 0.87 h × $0.69 ≈ **$0.60**.
- **Worst case:** `--max-hours 1.5` × $0.69 = **$1.04**. The job's own stop comes 13 minutes before the laptop
  deadline, and boot takes about 6, which leaves about 71 minutes of job time for about 45 minutes of steps (1.6×
  margin).
- **Cap asked for:** **$1.04** (inside M5's registered $4 GPU). GPU after: at most $11.3637 + $1.04 = **$12.40 of $20**.

### Together

Expected about **$0.69**; worst case **$1.29** ($1.04 GPU + $0.25 API).

## 4. The held-out set is sealed and untouched (checked 2026-12-10)

| Check | Result |
|---|---|
| Hashes of the private store's files against `prereg/sealed.sha256` (`s15.seal.check`, hashing only; no content read) | both equal: `heldout_main.jsonl` `6f9a49b5…`, `heldout_injection.jsonl` `0d2adc43…` |
| Private store's history (`vamsialladev/stage15-heldout`, private) | two commits, both 2026-12-04: the store's setup, then the seal. Nothing since |
| Local copy | clean working tree; file times 2026-12-04 14:46 (the seal) |
| Every answer ever recorded (`results/runs/*`, `results/pod/*/runs/*`) | case sets are dev only: dev_main 3,310, dev_injection 330, pii 660, safety 528; **no held-out case** |
| Single-scoring marker `results/heldout/scored.json`, `heldout/answers/`, `heldout/scores/` | none exist |
| Pod tasks | only `m5` names a held-out set (`steps.plan`); M4's sessions ran none |

## 5. How the rule is applied (frozen before any held-out answer exists)

`scripts/decide.py` applies registration §8 through `s15.decision` and was merged before M5 started. Its tests and 4
planted bugs prove it on invented data. It reads the private per-case held-out scores (paired joint-exact
comparisons, valid output), the public held-out summaries (injection resistance, arm A's cost per request), and the
saved dev runs re-scored from raw answers (system safety in every run, model-alone safety recall, PII leaks).
C pools its three seeds. Cost inputs are flags:

- **GPU:** $0.69/h (L4 Secure Cloud, as billed in M4).
- **Requests per hour:** at 8 in flight, as measured in M4: B 29,501.5 (B0's run, the only B throughput
  registered), C 27,401.1 (C13), D 2,451.1 (4 cores, one at a time).
- **Training:** $11.3637, every GPU session before M5, failed ones included.
- **4-vCPU price:** a public on-demand list price read on the run day, with its source recorded.

The driver also prints the 4-vCPU price below which D would pass the cost line: about $0.0014 an hour at base
volume, which no CPU server costs. So line 5 does not hinge on that choice. Every line prints PASS or FAIL. A line
that cannot be computed is FAIL.

## 6. Stop rules

- One API run set and one GPU session. If either fails, stop and report. No re-run without the owner: a re-run after
  seeing held-out answers would pick the better number.
- Scoring happens once; the scorer refuses a second claim.
- Everything that leaves the laptop is a summary (rates, intervals, counts), never a held-out case or answer.
