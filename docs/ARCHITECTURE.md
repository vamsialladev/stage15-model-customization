# Architecture

Stage 15 of a simulated client engagement for a fictional hotel group. All data is public (MultiWOZ 2.2,
deepset/prompt-injections) or synthetic (personal information only). The question it answers: **is fine-tuning a
small open model worth it for guest-request triage, compared with prompting an API model?**

## System at a glance

```mermaid
flowchart LR
    subgraph Sources["Pinned public sources"]
        MW["MultiWOZ 2.2<br/>(commit fe0c8e6)"]
        DS["deepset/prompt-injections<br/>(revision 4f61ecb)"]
        S12["Stage 12 safety set<br/>+ rules (by hash)"]
    end
    subgraph Build["Data build (laptop, $0)"]
        FB["fetch_raw.py<br/>SHA-256 per file"]
        BD["build_data.py<br/>selection, dedup, PII synth"]
        MAN["manifest + seal<br/>(committed)"]
        STORE[("private store<br/>held-out cases")]
    end
    subgraph Arms["Four arms, one contract"]
        A["A: Claude Haiku 5.5<br/>prompted (API)"]
        B["B0 / B5: Qwen3-4B<br/>zero / five-shot (vLLM)"]
        C["C: Qwen3-4B + LoRA<br/>3 seeds (vLLM)"]
        D["D: C merged, GGUF Q4_K_M<br/>(llama.cpp, CPU)"]
    end
    subgraph Score["Scoring and decision"]
        R["runner: spans without text,<br/>ledger reserve/settle"]
        SC["strict contract + metrics"]
        ST["cluster bootstrap 95% CI"]
        DR["decision rule (prereg §8)"]
    end
    MW --> FB
    DS --> FB
    FB --> BD
    S12 --> BD
    BD --> MAN
    BD --> STORE
    MAN --> R
    STORE -->|M5 only, once| R
    A --> R
    B --> R
    C --> R
    D --> R
    R --> SC --> ST --> DR
```

## GPU session (ADR 0009, ADR 0013)

```mermaid
sequenceDiagram
    autonumber
    participant L as Laptop (scripts/pod.py)
    participant R as RunPod API (runpodctl, key in env only)
    participant P as Pod (Secure Cloud, one 24 GB GPU)
    participant W as Watchdog (detached, keeps laptop awake)
    L->>L: preflight (names only), cap check incl. sessions still up
    L->>R: pod create --cloud-type SECURE (image by digest, job settings, file token)
    R-->>L: pod (only safe fields kept)
    L->>L: Secure Cloud evidence, else delete at once
    L->>W: start (deadline = start + max hours)
    P->>P: clone repo at commit, install pod extras (image torch/vLLM held fixed)
    P->>P: fetch pinned data, rebuild, refuse unless manifest + seal match
    P->>P: task steps (probe / m4 / m5)
    L->>P: GET /status, logs (Bearer token) ... until done
    L->>P: GET /results.tgz, safe extract (m5 answers to the private store)
    L->>R: pod delete (by id and by name)
    L->>R: pod list --all, network-volume list = teardown proof
    W-->>R: delete at the deadline if the laptop never did
```

### Steps per task (`src/s15/pod/steps.py`)

| Task | Steps, in order | Held-out? |
|---|---|---|
| `probe` | data check; base model on 5 dev cases; 2 training steps on the real model; LoRA serving on 5 cases; merge | no |
| `m4` | data check; **B0 and B5 on dev first** (baseline before any training); throughput; train C × 3 seeds; C on dev; median seed; merge and quantize; D on dev | no |
| `m5` | data check; adapters from M4 (checked by SHA-256); B*, C × 3, D on held-out; answers only | yes, once |

## Components

| Component | File | Responsibility |
|---|---|---|
| Labels and slots | `src/s15/labels.py` | Five services, MultiWOZ informable slots, Stage 12 triage labels |
| Output contract | `src/s15/contract.py` | The whole answer must be one JSON object with the right keys; anything else is invalid and wrong |
| Scoring | `src/s15/scoring.py` | Service, joint exact match, slot F1, planted-label rate, system safety (rules OR model OR invalid), PII leaks |
| Statistics | `src/s15/stats.py` | Cluster bootstrap (cases resampled with all their runs), paired differences, Clopper-Pearson |
| Prompts | `src/s15/prompts.py` | Frozen instructions (`extract@1`, Stage 12 `triage@2`), pinned by SHA-256 |
| Data | `src/s15/data/` | Pinned sources, selection, dedup and contamination, synthetic PII, write-once seal |
| Arms | `src/s15/arms/` | Anthropic client (no temperature, no retries) and OpenAI-compatible client (local or https only) |
| Runner | `src/s15/runner.py` | Reserve, call, span without text, settle, record; re-scorable raw answers |
| Tracing | `src/s15/tracing.py` | OpenTelemetry GenAI spans, attribute allow-list, content attributes refused, JSONL exporter |
| Ledger | `src/s15/ledger.py` | Micro-dollar ledger, owner caps (API $2, GPU $20), reserve before spend |
| Cost model | `src/s15/costs.py` | Cost per 1,000, busiest-hour sizing, 12-month total, break-even volume (projections) |
| Decision | `src/s15/decision.py` | Pre-registered rule over arm evidence |
| Training | `src/s15/train/` | Registered LoRA config, plain PyTorch loop, merge; tiny in-memory model for CI |
| GPU tooling | `src/s15/pod/`, `scripts/pod.py`, `scripts/pod_job.py` | Sessions, wrapper, file server, task steps |

## Scaling path (roadmap, not built)

- **Serving D for real traffic:** one llama.cpp process per vCPU group behind a queue; size for the busiest hour
  (cost model), scale out on queue depth. Measured requests per hour come from M4 / the runner benchmark.
- **More properties:** the cost model already reports 2, 20 and 100 properties; the break-even volume says where
  self-hosting starts to pay.
- **Retraining:** a monthly job on new, labelled, de-duplicated data, gated by the same held-out style check and
  planted-bug proofs. Not built.
