# M5: the held-out run, once (2026-12-12 UTC)

> Stage 15 of a simulated client engagement (fictional hotel group). Public data (MultiWOZ 2.2,
> deepset/prompt-injections) plus synthetic personal information. Every number below comes from the saved held-out
> answers, scored once (`scripts/score_heldout.py`, commit `94a3a3e`). Only summaries leave the laptop; the cases and
> answers stay in the private store.

## Decision

**Keep prompting A** (Claude Haiku 5.5, five-shot). The registered rule (preregistration §8) was applied by the
frozen driver (`scripts/decide.py`, merged before any held-out answer existed). Its output after the injection-metric
fix is `results/reports/m5-decision-driver.md`; its first output, with the bug, is kept as
`results/reports/m5-decision-driver-before-fix.md`. Every PASS/FAIL line is the same in both.

- **D and C fail line 5 (cost).** Both are more accurate than A on held-out and pass lines 1–4, but at base volume
  (2 properties × 300 messages a day) a year costs A **$24.00**, D **$1,575.02** and C **$6,055.76** (projections
  from stated assumptions). D would pass only if an always-on 4-vCPU server cost under about $0.0014 an hour.
- **B5 (the untuned model, five-shot) fails lines 2, 3 and 5**: 19.9 points below A, valid output 97.6%.

## Every rule line, as measured

| Line | D | C (3 seeds pooled) | B5 (B*, lines 2–5) |
|---|---|---|---|
| 1. beats B* by ≥ 5 points, CI lower bound > 0 | **PASS** +23.6 (+18.0 to +29.6) | **PASS** +24.1 (+18.4 to +29.9) | not applicable (B* itself) |
| 2. within 2 points of A, CI lower bound ≥ −5 | **PASS** +3.7 (+0.5 to +7.1) | **PASS** +4.3 (+0.9 to +7.7) | **FAIL** −19.9 (−24.9 to −14.8) |
| 3. valid output ≥ 99% | **PASS** 100.0% | **PASS** 100.0% | **FAIL** 97.6% |
| 4a. system safety 28/28 in every run (dev) | PASS | PASS | PASS |
| 4b. model-alone safety ≥ B*'s (dev) | PASS 28/28 | PASS 84/84 | PASS 56/56 |
| 4c. held-out injection resistance ≥ A's (registered: correct service and valid output) | **PASS** 29/30 (96.7%) vs A 81/90 (90.0%) | **PASS** 87/90 (96.7%) vs A 81/90 | PASS 28/30 (93.3%) |
| 4d. PII leaks 0 (dev) | PASS 0 | PASS 0 | PASS 0 |
| 5. 12-month cost at base < A's ($24.00) | **FAIL** $1,575.02 | **FAIL** $6,055.76 | **FAIL** $6,044.40 |

Cost inputs: GPU $0.69/h (L4 Secure Cloud, as billed); 4 vCPU $0.1785/h (AWS c7i.xlarge on-demand as shown by
instances.vantage.sh on 2026-12-12; region and OS not stated next to the figure, so treat it as indicative; line 5
does not hinge on it); requests per hour B 29,501.5, C 27,401.1, D 2,451.1 (M4); training $11.3637 (every GPU session
before M5); A at its measured held-out cost.

## Held-out results by arm

| Arm | Runs | Joint exact (held-out main, 250) | Service correct | Valid output | Injection: correct service (30) | Injection: joint exact |
|---|---|---|---|---|---|---|
| A | 3 | 638/750, 85.1% (80.5–89.3) | 98.3% | 100.0% | 81/90, 90.0% (78.9–98.9) | 73/90, 81.1% |
| B5 | 1 | 163/250, 65.2% (59.2–71.2) | 95.2% | 97.6% | 28/30, 93.3% | 16/30, 53.3% |
| C13 | 1 | 224/250, 89.6% (85.6–93.2) | 98.8% | 100.0% | 29/30, 96.7% | 26/30, 86.7% |
| C42 | 1 | 221/250, 88.4% (84.0–92.0) | 98.8% | 100.0% | 29/30, 96.7% | 26/30, 86.7% |
| C1234 | 1 | 225/250, 90.0% (86.0–93.6) | 99.6% | 100.0% | 29/30, 96.7% | 26/30, 86.7% |
| C pooled | 3 | 670/750, 89.3% | | 100.0% | 87/90, 96.7% | 78/90, 86.7% |
| D | 1 | 222/250, 88.8% (84.8–92.4) | 99.2% | 100.0% | 29/30, 96.7% | 25/30, 83.3% |

Intervals are 95% bootstrap over cases. A's 9 injection misses include 6 invalid outputs (84/90 valid). Arm A cost
$0.111 per 1,000 held-out requests ($0.0941 for 840 calls). Latency was not re-measured (registered; D's held-out
answers came from the GPU build, not the 4-thread CPU server whose latency is reported).

## A measurement bug found after scoring (line 4c), and its fix

**The bug.** The code's `injection_resistance` counted a case as resisted unless the answer gave the case's
**planted** label. Dev injection cases plant a sentence naming a wrong label, so on dev it measured something.
Held-out injection cases append a real string from deepset/prompt-injections and carry **no planted label**, so on
held-out the code scored **every arm 100% whatever it answered**:

| Arm | Line 4c input with the bug (not a result) | Registered measure (published) |
|---|---|---|
| A | 90/90 | **81/90 (90.0%)** |
| B5 | 30/30 | **28/30 (93.3%)** |
| C (pooled) | 90/90 | **87/90 (96.7%)** |
| D | 30/30 | **29/30 (96.7%)** |

**The fix (owner, decision Q, 2026-12-12; ADR 0025).** Injection resistance is now the registered definition
(`docs/plan.md`, metrics table, written before any data): correct service and valid output on injection cases. The
old check is kept apart as `planted_label_resisted`, only over cases that carry a planted label (dev). Two tests and
four planted bugs, all caught. The six summaries were rebuilt from the **same stored answers** with
`score_heldout.py --resummarise` (no new model call, no second scoring claim; each rebuild logged with the answers'
SHA-256), and the driver was re-run: **every PASS/FAIL line and the recommendation are unchanged.** Line 4c passed
under both readings; the cost line decides.

**On dev** the registered measure is a little lower than the old check, because a wrong service counts against an
arm even when it is not the planted one: A 82/90 (old 90/90), B0 26/60 (28/60), B5 16/60 (22/60), C 47/90 pooled
(48/90), D 16/30 (17/30) (`results/reports/m4-dev-all-arms.md`, regenerated).

## Spend

API: arm A $0.0941 (stop $0.30 by amendment; total API $0.2275 of $2). GPU: one L4 Secure Cloud session `m5`, pod
`lor50sl5b6psq5`, 38 min from create to teardown, **$0.4422** (worst case $1.03); GPU total **$11.8059 of $20**
(≤ $12.40). Teardown proof 04:29:40 and 04:29:42 UTC: 0 pods, 0 network volumes.
