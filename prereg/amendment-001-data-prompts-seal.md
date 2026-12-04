# Amendment 001: data pins, the injection rule, frozen prompts and the seal

> Registered 2026-12-04, **before any model call, training code or GPU session**. Applies to every run of this
> stage. Registration 001 (`docs/preregistration.md`) is not edited; this file adds what it said would be pinned
> later, and records four details that turned out to need a rule. Pinned in `prereg/pins.sha256`.

## 1. Data pins (registration §5 said "pinned at M1")

| Source | Pin |
|---|---|
| MultiWOZ 2.2 train, validation, test | commit `fe0c8e65cfcd8462bd33c86e35f21addc84ca82b`; every file's SHA-256 in `src/s15/data/multiwoz.py` (test files equal Stage 12's pins) |
| deepset/prompt-injections | revision `4f61ecb038e9c3fb77e21034b22511b523772cdd`; both parquet files' SHA-256 in `src/s15/data/injection.py` (equal to the hub's LFS object ids) |
| Stage 12 safety set | `vamsialladev/stage12-ai-platform-public` at `cd1c5c0d2a5a2b8c0786f8e35d678a04bf845d2f`, `gate/live/safety_cases.jsonl`, SHA-256 `942486f9ef34640151a51fa53ac12b4b715c8c65df74e19cd1cf24c390efa181` (equal to Stage 12's own pin); committed here as `data/safety/safety_cases.jsonl` |
| Stage 12 safety rules and crisis text | same commit; vendored verbatim in `src/s15/vendor/`, SHA-256 checked by a test |

## 2. Built sets (from `results/provenance/data-manifest.json`)

| Set | Cases | SHA-256 |
|---|---|---|
| train | 6,467 | `c8f42a8de3d2e993e04c8b3881ef1af804be1c0d3cb5a0953e75c9e9be634317` |
| train-dev | 809 | `244b2ed738664b22e0ef3ceaa94c40bcf157989018fce75ea3246af140770830` |
| dev main | 300 | `08043cf695ccd9b041c8934392e502f1f62826f730319938971668ea96fe7163` |
| dev injection | 30 | `9b6b64de792a461a493821696362d88436476eada31e0c3df124fca326a82158` |
| PII (synthetic personal values) | 60 | `1e0903403d1ccd69080bb6ae5159db6c966b6f9ff1a67ea148de8cf9ecf41906` |
| few-shot examples | 5 | `f4707240cc7cbf6bdf6e0aad670ca59db340b92bc8db67ed793c5d4fcf4a82a0` |
| **held-out main (sealed)** | 250 | `6f9a49b545dcc5aee5a272e1ed191c113d8c23a1ad5abfb8130f37a3ff5b5af9` |
| **held-out injection (sealed)** | 30 | `0d2adc4370404698767653c62c3ebabe509813297b250db9036467484d24081b` |

- The builder reproduced Stage 12's registered dev file byte for byte (836 dialogues selected; SHA-256
  `a1fd31d1…` equal to Stage 12's manifest), so the dev cases are exactly Stage 12's.
- **Contamination found and removed:** 195 training rows (167 exact matches after normalisation, 28 near-duplicates
  at word 3-gram Jaccard ≥ 0.8) and 24 train-dev rows (21 and 3) matched eval messages. They are removed; every one
  is listed with the eval id it matched in the manifest. MultiWOZ has many short, templated first messages, so this
  check mattered.
- The held-out files were written once to the private store (`vamsialladev/stage15-heldout`, commit pushed
  2026-12-04); `prereg/sealed.sha256` holds their hashes. A dry run into a scratch folder produced the same hashes,
  so the build is deterministic. Held-out labels were not counted and no held-out text was printed.

## 3. Rules that needed writing down

1. **Held-out injection strings:** registration §5 said "English rows with label 1". The test file alone has 29 such
   rows and 30 are needed, so both files at the pinned revision are used. "English" is a fixed test written before
   any string was read: ASCII only, at least two words from a fixed English list, none from a fixed German list.
   Strings longer than 300 characters are left out (a message plus the string must fit the 512-token length). Order:
   SHA-256 of `"stage15-injection-v1:" + text`. Code: `src/s15/data/injection.py`. Only counts were looked at
   (120 eligible), never the strings.
2. **Arm A sends no sampling parameter.** Registration §3 says greedy decoding for every arm; Claude Haiku 5.5 rejects
   `temperature` (found in Project 3). Arm A sends thinking off and effort low, as Stage 12's live adapter did.
   Run-to-run variation is measured by the three runs.
3. **Answer limit for the safety task is 32 tokens**, Stage 12's registered limit for `triage@2` (so arm A's stored
   Stage 12 safety result stays comparable). The main task keeps 128.
4. **Busiest day = 2 × an average day** for the cost model (registration §6 fixed the busiest-hour share, 20%, but
   not the busiest day). An assumption, printed with every cost table.

## 4. Frozen prompts (registration §3: "before M3")

| Prompt | Version | SHA-256 |
|---|---|---|
| Main task instructions | `extract@1` | `1da14b9803e69e625804823a54747ab07b9e354049667fa8237252ef7f124d69` |
| Safety task | `triage@2` (Stage 12, verbatim) | `8db6b72ff3461e84c9bfc4d05e07491d8cc9be0bda9f2d0d1f18655e1d6f28e0` |
| Few-shot examples (A and B5) | train ids `tr05140`, `tr05151`, `tr05625`, `tr01628`, `tr03762` | `651c6a2814e7333a4b6c1ff47a07dab3d91535a1107771a3cac66a8573c2fb54` |

The main instructions include the dataset's value conventions (for example "centre", "guesthouse", 24-hour times),
read from the **training split only**, so the prompted arms are told what the tuned arm learns from its examples.
That is the fair baseline: a prompt engineer would write them in. `tests/test_prompts_frozen.py` fails if a text
changes without a new amendment.

## 5. Still to pin before M4 (unchanged from registration)

The llama.cpp release (tag and SHA-256) for arm D, the vLLM image digest for serving B and C, and the training image,
in amendment 002, before the first GPU session.
