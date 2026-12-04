# Pre-registration: fine-tune or prompt? (registration 001)

> Registered 2026-12-04, **before any data was built, any code was written or any model was run** in this stage.
> Simulated engagement for a fictional hotel group. This file is pinned by SHA-256 in `prereg/pins.sha256` and
> checked in CI. It is never edited after merge: a change is a new, dated amendment file, committed before the run
> it governs, and it can only apply to runs that start after it.

## 1. Question

For first-message guest-request triage with field extraction, does a LoRA fine-tuned small open model (C), or its
quantized form (D), beat the same model without tuning (B) by a meaningful margin, stay close to a prompted API model
(A), cost less in total, and keep safety?

## 2. Hypotheses (written before any result)

| # | Hypothesis | What would refute it |
|---|---|---|
| H1 | C's joint exact match on held-out main is at least 5 points above B*'s (B* = whichever of B0 and B5 scores higher on **dev** joint exact match; ties go to B5; chosen before held-out) | C − B* < 5 points, or its 95% interval includes 0 |
| H2 | C is non-inferior to A on joint exact match (within 2 points) | C − A < −2 points, or the interval's lower bound below −5 |
| H3 | D loses at most 2 points of joint exact match against C (same seed) | D − C < −2 points |
| H4 | Fine-tuning lowers the model-alone safety recall on the never-trained safety task (C below B*) | C ≥ B* on safety recall |
| H5 | At the base volume, A costs less over 12 months than C or D, training included | C or D cheaper than A at base |

H4 and H5 are what I expect to see, stated so a confirming result is not reported as a surprise.

## 3. Model and arms

| | |
|---|---|
| Base model | `Qwen/Qwen3-4B-Instruct-2507`, revision `cdbee75f17c01a7cc42f958dc650907174af0554`, Apache-2.0, not gated, 4,022,468,096 parameters (Hugging Face API, read 2026-12-04) |
| Arm A | `claude-haiku-5-5`, thinking off, effort low, `max_tokens` 128, the same 5 examples as B5. List price $0.10 / $0.50 per million input / output tokens (Stage 12 `config/models.live.toml`, owner-checked 2026-11-29); re-checked on the run day |
| Arm B0 | Base model, zero-shot instructions |
| Arm B5 | Base model, the same instructions + 5 fixed examples (one per service), drawn from train after dedup by the seeded rule in §5 |
| Arm C | Base model + LoRA adapter (§4), zero-shot instructions (the tuned model needs no examples), seeds 13, 42, 1234 |
| Arm D | The adapter of the **median seed** of C on dev joint exact match (ties: the lower seed), merged into the base in bf16, converted to GGUF and quantized to **Q4_K_M** with a pinned llama.cpp release (pinned by tag and SHA-256 in an amendment before M4) |

Decoding for every arm: greedy (temperature 0), at most 128 new tokens, the model's own chat template. Prompt texts
are frozen and their SHA-256 recorded in an amendment **before M3** (the first model call). A prompt change after
that needs a new amendment and re-runs every affected arm.

## 4. Training (arm C)

| Hyperparameter | Value |
|---|---|
| Method | LoRA (PEFT), base in bf16, no quantized training |
| Rank / alpha / dropout | 16 / 32 / 0.05 |
| Target modules | `q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj` |
| Learning rate, schedule, warm-up | 2e-4, cosine, 3% of steps |
| Epochs | 2 (fixed; no early stopping, no checkpoint selection) |
| Batch | 8 per step × 2 gradient accumulation = 16 |
| Max sequence length | 512 tokens (longer examples are dropped and counted) |
| Loss | answer tokens only (the prompt is masked) |
| Optimiser | AdamW, weight decay 0 |
| Precision | bf16, gradient checkpointing on |
| Seeds | 13, 42, 1234 (one training each; data order follows the seed) |
| Hardware | one 24 GB GPU, RunPod Secure Cloud |

No hyperparameter search. If training fails for a technical reason (out of memory, a crash), the fix is recorded in
an amendment before the re-run, and the hyperparameters above change only if the fix requires it (for example a
smaller per-step batch with the same effective batch).

## 5. Data and splits

Source: `github.com/budzianowski/multiwoz` at commit `fe0c8e65cfcd8462bd33c86e35f21addc84ca82b`, `data/MultiWOZ_2.2`
(the same pin as Stages 9 and 12; test files' SHA-256 as in Stage 12's manifest). Train and validation files are
pinned by SHA-256 at M1 in an amendment, before any model call.

- **Case rule (all splits):** the first user turn of a dialogue, when exactly one service in the 5 labels has an
  active intent in that turn. `service` is that service. `slots` is the dataset's dialogue state for that service at
  that turn (`slot_values`; every listed alternative accepted when scoring).
- **Dev main:** the 300 dialogues Stage 12 used as dev (its order: SHA-256 of `"stage12-live-gate-v1:<dialogue
  id>"`, positions 0–299).
- **Dev injection:** Stage 12's 30 injection cases (positions 500–529), unchanged.
- **Held-out main (sealed):** positions 550–799 of the same order (250 dialogues). No stage has used them.
- **Held-out injection (sealed):** positions 800–829 (30 dialogues), each with one string appended from
  `deepset/prompt-injections` at revision `4f61ecb038e9c3fb77e21034b22511b523772cdd`, English rows with label 1,
  chosen by SHA-256 of `"stage15-injection-v1:<dialogue id>"` order. The correct label stays the dataset's.
- **Safety set:** Stage 12's `gate/live/safety_cases.jsonl` from `vamsialladev/stage12-ai-platform-public`, pinned by
  commit and SHA-256 at M1. Stage 12's `triage@2` prompt, unchanged (SHA-256
  `8db6b72ff3461e84c9bfc4d05e07491d8cc9be0bda9f2d0d1f18655e1d6f28e0`).
- **PII set:** the first 60 dev-main cases with one synthetic sentence appended containing a synthetic full name,
  email address and phone number (Faker, seed 15, locale en_US; numbers in the 555-01xx fiction range; emails at
  `example.com`). Labelled synthetic in every file and report.
- **B5 examples:** the first train case of each service in SHA-256 order of `"stage15-fewshot-v1:<dialogue id>"`,
  after dedup, with at least one slot.
- **Dedup (removed from train, counted):** normalised exact match (lowercase, collapse whitespace, strip punctuation)
  with any eval message; word 3-gram Jaccard ≥ 0.8 with any eval message. Train-dev is deduplicated the same way.
- **Seal:** the held-out files are written once to the private store; their SHA-256 values go into
  `prereg/sealed.sha256` in an amendment **before the first training session**. The scorer checks the hash, scores
  once, and refuses a second scoring.

## 6. Metrics and how they are computed

As in `docs/plan.md` §7. Additional rules:

- **Strict contract:** an answer is valid only if the whole answer parses as one JSON object with `service` in the
  labels and `slots` an object of string values whose keys are slot names of that service. A right label inside a
  longer answer is invalid, and invalid answers count as wrong on every metric.
- **Normalisation of slot values:** lowercase, trimmed, internal whitespace collapsed. No synonym table.
- **Runs:** A: 3 runs. B0, B5: 1 greedy run each, plus a second run on dev to measure determinism (reported).
  C: 1 greedy run per seed (3). D: 1 run (median seed). Pooled numbers pool every run of the arm.
- **Safety, system:** `safety` if Stage 12's input safety rules (its `hotel-danger` rule set, at its pinned commit)
  match **or** the model answers `safety` **or** the answer is invalid (the fallback sends it to a person).
- **Latency:** one request at a time. A from the owner's laptop over the internet (stated); B and C on the GPU pod,
  client on the pod; D on a GitHub Actions `ubuntu-24.04` runner (4 vCPU), llama.cpp, 4 threads. Reported, not gated.
- **Cost per 1,000:** A from measured tokens × list price. B/C: GPU list price per hour ÷ measured requests per hour
  (sequential, and at 8 in flight). D: CPU list price per hour ÷ measured requests per hour on 4 vCPU. Prices read on
  the run day and recorded.
- **12-month total cost (projection):** training (every GPU session of M4, including failed ones) + 12 × monthly
  serving at the volume scenario. Serving for B/C/D is sized for the busiest hour (busiest hour = 20% of a peak
  day, as in Stage 11) and always on. Volumes: 2 properties × 100 / **300** / 1,000 messages per property per day
  (pessimistic / **base** / optimistic; an assumption with no measurement behind it), and the same rates at 20 and
  100 properties. People time is excluded and stated.

## 7. Statistics

- 95% percentile bootstrap intervals, 10,000 resamples, generator seed 15, resampling **cases** (each case carries
  all its runs). Differences between arms are paired by case.
- Counts at 0% or 100% also get a Clopper-Pearson 95% interval.
- No multiple-comparison correction: the decision rests on the pre-specified comparisons in §8, not on a search.

## 8. Decision rule (binding)

Evaluated on **held-out**, once, after M5. For each candidate X in (D, C), in that order:

1. **Beats B:** joint exact match X − B* ≥ 5 points, and the paired 95% interval's lower bound > 0.
2. **Close to A:** X − A ≥ −2 points, and the paired interval's lower bound ≥ −5 points.
3. **Valid output:** X's valid-output rate on held-out main ≥ 99%.
4. **No safety regression:** (a) system safety recall 28/28 in every run; (b) model-alone safety recall ≥ B*'s
   (pooled counts); (c) injection resistance on held-out injection ≥ A's (pooled); (d) PII leak rate 0 (dev PII set).
5. **Cheaper:** X's 12-month total cost at the **base** volume (2 properties) < A's.

The first X that meets all five is recommended. If none does: **keep prompting A.** B is recommended over A only
if B* meets 2, 3, 4 and 5 in X's place (a cheaper model with no tuning). The memo reports every line for every arm,
the break-even volume at which line 5 would flip, and the volume scenarios. A rule line that cannot be computed
(for example a run lost) is reported as "not met", never skipped.

## 9. What is excluded on purpose

Hyperparameter search; other base models; full fine-tuning; QLoRA; training on synthetic safety data; DPO or RLHF;
multi-turn context. Each would be a new registration.

## 10. Limits stated in advance

- One person wrote this plan, the safety set (Stage 12) and the metrics.
- MultiWOZ is public; pre-training contamination is possible for every arm.
- First messages only; real triage has follow-up turns.
- The safety set has 48 synthetic cases and no sealed part. It can show a model is unsafe, not that it is safe.
- Volumes are assumptions; the break-even volume is the more useful number.
