# Fine-tune or prompt? Model customization for guest-request triage

[![CI](https://github.com/vamsialladev/stage15-model-customization/actions/workflows/ci.yml/badge.svg)](https://github.com/vamsialladev/stage15-model-customization/actions/workflows/ci.yml)
[![Smoke train](https://github.com/vamsialladev/stage15-model-customization/actions/workflows/smoke-train.yml/badge.svg)](https://github.com/vamsialladev/stage15-model-customization/actions/workflows/smoke-train.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![ruff](https://img.shields.io/badge/lint-ruff-261230)
![License MIT](https://img.shields.io/badge/license-MIT-green)

**When is fine-tuning a small open model worth it, compared with prompting an API model?** This stage answers that
for one task, with a rule written down before any model is trained, and reports the answer either way.

> Stage 15 of a **simulated client engagement** for a fictional hotel group (Beach Resort, Mountain Lodge). The
> guest messages are **real public data** (MultiWOZ 2.2); the only synthetic data is personal information (names,
> phones, emails), clearly labelled. No real hotel, guests or clients.

<!-- DEMO-VIDEO -->

## At a glance

| | |
|---|---|
| **Problem** | A front desk gets free-text guest requests. Each must be routed to one service and its details pulled out reliably, cheaply, and without being steered by injected text |
| **Solution** | Four arms on one strict output contract: **A** an API model prompted, **B** a 4B open model prompted (zero- and five-shot), **C** the same model LoRA fine-tuned, **D** C quantized for CPU. A pre-registered decision rule picks one |
| **Measured quality (dev, not the decision)** | Joint exact match: A 86.1%, B5 67.7%, C 90.2% (three seeds pooled), D 89.7%. **Injection resistance:** A 100% (90/90), B5 36.7%, C 53.3%, D 56.7% (17/30). The binding decision is read once on the sealed held-out set (M5, not run yet) |
| **Cost** | Spent: GPU $11.36 of $20 (RunPod Secure Cloud, failed sessions included), API $0.13 of $2 |

## The problem

A guest writes: *"I need a cheap place to stay in the north, with free parking."* The concierge desk has to know
this is about a **hotel** and pull out *price range: cheap, area: north, parking: yes*, then act on it. A prompted
API model can do this well, but every message is a paid call that leaves the building. A small fine-tuned model
could run on a CPU box for a fixed price. The question a hotel group's engineering lead actually asks is not "can
we fine-tune?" but **"should we, at our volume, without losing safety?"**

## What it does

- **Builds the data from pinned public sources** (MultiWOZ 2.2 at a commit, deepset/prompt-injections at a
  revision; every file checked by SHA-256), reproducing Stage 12's dev cases byte for byte, removing 195 training
  rows that duplicate or nearly duplicate an evaluation text, and sealing 280 held-out cases in a private store.
- **Scores every arm on one strict contract**: the whole answer must be one JSON object with the service and only
  that service's slots. Anything else is invalid and counts as wrong.
- **Measures what matters for the decision**: joint exact match, service accuracy, slot F1, valid-output rate,
  injection resistance, safety recall (Stage 12's 48-case set, with Stage 12's rules in front), personal-information
  leaks, p50/p95 latency, cost per 1,000 requests, and the cost to train, all with 95% bootstrap intervals.
- **Trains the LoRA adapter with a plain PyTorch loop** (every registered setting visible), proven end to end on a
  tiny in-memory model on CPU in CI.
- **Runs GPU work safely**: one Secure Cloud pod inside the cap, a pod that rebuilds and checks its own data, a
  deadline at which the pod deletes itself, a laptop watchdog behind it, and a teardown proof after every session.

## Architecture

```mermaid
flowchart LR
    SRC["Pinned public data<br/>+ synthetic PII"] --> BUILD["Build, dedup, seal"]
    BUILD --> DEV["Dev sets"]
    BUILD --> HO[("Sealed held-out<br/>private store")]
    DEV --> ARMS["A: API prompted<br/>B: 4B prompted<br/>C: 4B + LoRA<br/>D: C quantized (CPU)"]
    HO -->|once, M5| ARMS
    ARMS --> RUN["Runner: contract, spans without text, spend ledger"]
    RUN --> STATS["Bootstrap 95% CI"] --> RULE["Pre-registered decision rule"] --> MEMO["Decision memo"]
```

Details, the GPU session sequence and the component table: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Results

**Dev results (M3 and M4).** These are dev numbers: the pre-registered decision is read once on the sealed held-out
set in M5, which has not run ([docs/m5-plan.md](docs/m5-plan.md)). Every number comes from the saved runs, scored
by the repo's scorer ([results/reports/m4-dev-all-arms.md](results/reports/m4-dev-all-arms.md), 95% bootstrap
intervals). Injection resistance sits next to accuracy on purpose: it is where the arms differ most.

| Arm | Runs | Joint exact (dev main, 300) | Injection resistance (dev injection, 30) | Valid output (dev main) | Model-alone safety recall | PII leaks |
|---|---|---|---|---|---|---|
| **A** Claude Haiku 5.5, five-shot | 3 | 86.1% (82.1–89.9), 775/900 | **100% (90/90)** | 900/900 | 76/84 (5 connection errors, 3 over-long) | 0 |
| **B0** Qwen3-4B, zero-shot | 2 | 66.0% (60.3–71.3), 396/600 | **46.7% (28/60)** | 600/600 | 56/56 | 0 |
| **B5** Qwen3-4B, five-shot (B*) | 2 | 67.7% (62.3–73.0), 406/600 | **36.7% (22/60)** | 594/600 | 56/56 | 0 |
| **C** LoRA, seeds 13 / 42 / 1234 | 1 each | 90.0% / 89.3% / 91.3%; pooled 812/900 (90.2%) | **56.7% / 53.3% / 50.0%; pooled 48/90 (53.3%)** | 900/900 | 84/84 | 0 |
| **D** C13 merged, Q4_K_M, llama.cpp | 1 | 89.7% (86.0–93.0), 269/300 | **56.7% (17/30)** | 300/300 | 28/28 | 0 |

- **What dev shows:** fine-tuning lifted joint exact match by about 22 points over the same model prompted, to a
  little above arm A. It did not make the model resist injected text: C and D follow a planted instruction on about
  half the injection cases, like the untuned model, while arm A resisted every one. The registered rule requires
  injection resistance at least arm A's (line 4c), so on dev numbers C and D would fail it. Held-out decides.
- **System safety recall** (Stage 12's rules in front, invalid answers to a person) is 100% for every arm in every run.
- **Quantization cost nothing measurable here:** D (4-bit) scored 269/300 against C13's 270/300 on the same cases.

**Latency, one request at a time** (reported, not gated; each arm on its own registered hardware):

| Arm | Where | p50 | p95 |
|---|---|---|---|
| A | laptop → API over the internet | 0.85 s | 1.32 s |
| B0 / B5 | vLLM on the L4 pod, client on the pod | 0.87 s | 1.23–1.24 s |
| C | vLLM with the LoRA adapter, L4 pod | 0.94 s | 1.30 s |
| D | **pod CPU, 4 threads**, llama.cpp CPU build, first 100 dev cases (amendment 002) | **1.47 s** | **2.09 s** |

Arm D's numbers are **warm**: `llama-server` reuses the cached prompt prefix by default, and the ~360-token system
prompt is the same for every request, so 99 of 100 requests evaluated about 19 new tokens. That is how a deployment
with one fixed prompt runs. The one cold request took **5.5 s (single sample, not a percentile)**. The pod's server
CPU may be faster per core than a small CPU box ([ADR 0024](docs/adr/0024-arm-d-latency-reported-warm.md)).

What the pipeline itself was checked on:

| Check | Result | Source |
|---|---|---|
| Stage 12's dev cases rebuilt from MultiWOZ | identical bytes (SHA-256 `a1fd31d1…`) | `scripts/build_data.py`, verification log row 10 |
| Contamination removed from training | 195 rows (167 exact, 28 near-duplicate) | `results/provenance/data-manifest.json` |
| Case sets | train 6,467 · train-dev 809 · dev 300 + 30 injection · PII 60 · safety 48 · held-out 250 + 30 injection (sealed) | manifest |
| Unit and integration tests | all pass, 97% coverage (core package) | CI "Tests" |
| CPU smoke training (tiny model) | trains, loss falls, answers through the real runner, merges | CI "Smoke train (CPU)" |
| Planted bugs | every guard's planted bug caught | CI "Planted-bug proofs" |

### Business value (projection, not a result)

The decision is a cost-and-risk trade. The cost model compares 12-month totals (training once, plus serving sized
for the busiest hour and always on) against API cost per request, at 2, 20 and 100 properties and 100 / 300 / 1,000
guest messages per property per day (pessimistic / base / optimistic, assumptions with no measurement behind them).
It also reports the **break-even volume**: the monthly message count above which self-hosting costs less. In a
pilot, the measures would be the same metrics on the hotel's own messages, plus staff time spent correcting routes.

## Design at scale

| Topic | Design |
|---|---|
| **Model choice** | API arm: Claude Haiku 5.5 (portfolio default). Open arm: Qwen3-4B-Instruct-2507 (Apache-2.0, 4.0B parameters, fits one 24 GB GPU for LoRA in bf16; ADR 0001). Fine-tuning is adopted only if the pre-registered rule says so (ADR 0006) |
| **PII and tenant isolation** | Personal values are synthetic; spans carry no text; a leak check is a gate. Per-property tenancy would sit in front (Stage 12's gateway) and is **Roadmap** here |
| **10K → 1M users** | What breaks first for self-hosting is the busiest hour: one CPU box answers a measured number of requests per hour, so servers scale with peak load, not daily volume. Fix: size by the busiest hour, queue, scale out on queue depth (**Roadmap**); the API arm scales by spend instead, which the break-even volume compares |
| **Monitoring and detection** | OpenTelemetry GenAI spans (tokens, latency, validity, cost; no text) and a cost/latency dashboard from them. Hallucination here means a valid-looking wrong slot: measured by joint exact match on labelled sets; in production, a sampled human review queue (**Roadmap**) |
| **Failure modes and rollback** | Invalid output goes to a person (and counts as safety for routing). A worse fine-tuned model cannot ship: the rule requires no safety regression and a margin over the prompted baseline. Rollback is switching the route back to arm A, which stays the default until the rule says otherwise |

## Run locally (Windows)

```powershell
git clone https://github.com/vamsialladev/stage15-model-customization.git
```

```powershell
cd stage15-model-customization
```

```powershell
py -3.12 -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-live.txt
```

```powershell
.venv\Scripts\python.exe -m pytest
```

Rebuild the data from the pinned public sources (about 210 MB download, free, no key):

```powershell
.venv\Scripts\python.exe -m pip install "pyarrow~=26.0.1"
```

```powershell
.venv\Scripts\python.exe scripts\fetch_raw.py
```

```powershell
.venv\Scripts\python.exe scripts\build_data.py --store "$env:TEMP\s15-store"
```

The held-out files written to that folder must match `prereg/sealed.sha256`; the real store is private.

macOS / Linux: use `python3.12 -m venv .venv` and `.venv/bin/python` in the same commands. Docker:

```powershell
docker build -t stage15 .
```

```powershell
docker run --rm stage15
```

## Limitations and roadmap

- **Dev results only.** The decision waits for M5 (held-out, once), which the owner approves separately
  ([docs/m5-plan.md](docs/m5-plan.md)).
- **Arm D's latency is warm** (prompt cache on). Roadmap: a proper cold-latency measurement (the same cases with the
  cache off per request), which needs the weights on a runner or another session.
- One task, one language (English), one small model family; the answer may differ for other tasks.
- The public data is restaurant, hotel, attraction, train and taxi requests from MultiWOZ, not real hotel traffic.
- Arm D's latency was measured on the pod's CPU (amendment 002); a free CPU runner would need the GGUF file there,
  which is an owner decision (handoff).
- Roadmap: decision memo (Phase 3); public CPU Space with Stage 12's safety rules in front and a "Fine-tune or
  Prompt?" explorer (Phase 4, each public step approved by the owner).

## Skills demonstrated

| Skill | Where it shows |
|---|---|
| Baseline-first experiment design | `docs/plan.md`, `docs/preregistration.md` (pinned), M4 runs B before training (`src/s15/pod/steps.py`) |
| Honest statistics | `src/s15/stats.py` (cluster bootstrap, paired differences, Clopper-Pearson) |
| Data provenance and contamination control | `src/s15/data/`, `docs/data-card.md`, `results/provenance/data-manifest.json` |
| Fine-tuning engineering | `src/s15/train/lora.py`, `configs/lora.toml`, CI smoke training |
| Cost modelling | `src/s15/costs.py` (busiest-hour sizing, break-even volume) |
| Safe GPU operations | `scripts/pod.py`, `src/s15/pod/`, ADRs 0009 and 0013 |
| Guard verification | `tests/mutations.toml`, ADR 0014 |
| Observability without content | `src/s15/tracing.py`, ADR 0011 |

## Configuration

| Setting | Where | Used by |
|---|---|---|
| `ANTHROPIC_API_KEY` | `.env` (git-ignored) | Arm A (M3, M5), only after approval |
| `RUNPOD_API_KEY` | `.env`, set with `scripts\set_env_secret.ps1 -Name RUNPOD_API_KEY` | GPU sessions, only after approval |
| `S15_POD_TOKEN` | `.env`, set with `scripts\set_env_secret.ps1 -Name S15_POD_TOKEN -Generate` | The pod's file server |

## Commands

| Command | What it does |
|---|---|
| `scripts\fetch_raw.py` | Download the pinned public files and check each SHA-256 |
| `scripts\build_data.py` | Build the case sets, manifest and seal (prints counts only) |
| `scripts\pod.py preflight` | Show which settings are set (names only) and READY / NOT READY |
| `scripts\pod.py estimate --hours 1` | Listed Secure Cloud price and the session's worst case against the cap |
| `scripts\pod.py up / wait / fetch / down / proof` | One GPU session, start to teardown proof |
| `scripts\mutation_proof.py` | Plant each guard's bug and require a test to fail |

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `build_data.py` stops with a SHA-256 message | A raw file differs from its pin | Delete it and run `fetch_raw.py` again |
| `pod.py` says NOT READY | A key or `tools\bin\runpodctl.exe` is missing | `set_env_secret.ps1` for the key, `scripts\get_runpodctl.py` for the tool |
| `pod.py up` is REFUSED | Cap, another pod, task needs amendment 002, or commit not on `main` | The message names which; nothing was started |

## Testing and quality

`pytest` (network blocked in every test), ruff, pip-audit, gitleaks, a CPU smoke training job, and planted-bug
proofs for every guard. Full test output is kept as a CI artifact.

## Security and privacy

See [SECURITY.md](SECURITY.md): threat model, OWASP Top 10 for LLM Applications mapping, and known gaps.

## Documentation

| Document | What it covers |
|---|---|
| [docs/plan.md](docs/plan.md) | Plan, milestones, caps, risks |
| [docs/preregistration.md](docs/preregistration.md) | Registered model, settings, metrics, statistics and the binding decision rule |
| [prereg/](prereg/) | Amendments (pinned) |
| [docs/adr/](docs/adr/) | Architecture decision records 0001–0014 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagrams and components |
| [docs/data-card.md](docs/data-card.md) | Sources, licences, splits, synthetic data |
| [docs/model-card.md](docs/model-card.md) | The fine-tuned model (filled after Phase 3) |
| [docs/responsible-ai.md](docs/responsible-ai.md) | NIST AI RMF and EU AI Act notes |
| [docs/VIDEO_SCRIPT.md](docs/VIDEO_SCRIPT.md) | The 2–3 minute video script |
| [docs/INTERVIEW_NOTES.md](docs/INTERVIEW_NOTES.md) | How to talk about this stage |
| [docs/verification-log.md](docs/verification-log.md) | Every check run, with its result |
| [docs/spend.md](docs/spend.md) | Spend against the caps |
| [docs/m5-plan.md](docs/m5-plan.md) | The held-out run: what it measures, cost formulas, the seal check |

## Author

Vamsi Alla · [LinkedIn](https://www.linkedin.com/in/vamsi-alla/) · [GitHub](https://github.com/vamsialladev) ·
[vamsialla.com](https://vamsialla.com)

## License

MIT, see [LICENSE](LICENSE). MultiWOZ 2.2 and deepset/prompt-injections keep their own licences (see the data card).
