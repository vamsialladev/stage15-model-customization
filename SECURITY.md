# Security

Stage 15 of a simulated client engagement for a fictional hotel group. Public data (MultiWOZ 2.2,
deepset/prompt-injections) plus synthetic personal information. No real guests, no real hotel, no production
traffic.

## Reporting a problem

Please email vamsialla.dev@gmail.com with "stage15 security" in the subject. Do not open a public issue for a
security problem. I will reply within a week.

## What is protected, and from what

| Asset | Threat | Control | Proof |
|---|---|---|---|
| API and RunPod keys | Committed, printed, logged, or sent into the pod | Only in git-ignored `.env`, set with `scripts/set_env_secret.ps1` (hidden typing, prints the name only, `-Off` removes it); gitleaks pre-commit, pre-push and CI over the full history; secret scanning and push protection on the repo; `runpodctl` gets the key through its environment only and its raw output is never printed or stored; error text is masked; a RunPod key in the pod's environment is refused | Planted-bug proofs "Secrets" (3); `tests/test_pod_session.py` checks no key or token appears in any written file or printed line |
| Sealed held-out cases | Seen, tuned on, or scored twice | Kept in a private store repo; only SHA-256 public; CI fails if a held-out path is tracked; write-once; checked by hash before scoring; scored once per arm (a marker refuses a second time); held-out appears only in the `m5` pod task and its answers go to the private store | Planted-bug proofs "Seal" (6) |
| Training data | Contaminated with eval text | Exact and near-duplicate (word 3-gram Jaccard ≥ 0.8) removal across train, dev and held-out; the training builder refuses any eval text | Planted-bug proofs "Contamination" (3) |
| Spend | A run or a forgotten pod passes the cap | Micro-dollar ledger, owner caps API $2 / GPU $20; every paid call reserves its worst case first; a GPU session's worst case plus sessions still up must fit; the pod deletes itself at an in-pod deadline and a detached laptop watchdog deletes it 5 minutes later; teardown proof after every session | Planted-bug proofs "Spend cap" (4), "Teardown" (3), "In-pod deadline" (5) |
| Isolation of the GPU work | A pod on shared community hardware | Secure Cloud requested; a pod that cannot show it is Secure Cloud is deleted at once (Stage 11's pods never reported the field, so the pod's own price must equal the Secure listing) | Planted-bug proofs "Secure Cloud only" (3) |
| The pod's files | Anyone on the internet reading results through RunPod's proxy | A per-session random token on every request (constant-time compare); uploads limited by name pattern and size | `tests/test_pod_parts.py` file-server tests |
| Message content in telemetry | Prompts or guest text in spans | Attribute allow-list; content attributes (`gen_ai.prompt`, `gen_ai.completion`, ...) refused; long strings refused; `check_no_text` over every span file | Planted-bug proofs "No text on spans" (2) |
| The registered method | Rules changed after seeing results | Pre-registration and amendments pinned by SHA-256, checked in CI and in tests | Planted-bug proofs "Pre-registration" (2) |

## OWASP Top 10 for LLM Applications (2025)

| Risk | How this stage handles it | Residual risk |
|---|---|---|
| LLM01 Prompt injection | Dev and held-out injection sets (Stage 12's planted label sentences, and 30 real injection strings from deepset). Injection resistance is a gate: the fine-tuned model must not be worse than arm A. The model's output is data checked by a strict contract; it triggers no action | A tuned model can follow injections more often; that is measured and blocks adoption if worse |
| LLM02 Sensitive information disclosure | Personal values in the PII set are synthetic (Faker, `(555) 01xx` phones, `@example.com`); a PII leak (any personal value echoed in the answer) must be 0 for adoption; spans carry no text | Pattern-based leak check; synthetic data cannot show every real format |
| LLM03 Supply chain | Model by revision (`cdbee75f`), datasets by commit and file SHA-256, vLLM image by digest, `runpodctl` zip by SHA-256, llama.cpp by tag and SHA-256 (amendment 002); requirements pinned with `~=`; pip-audit and Dependabot | Training and pod extras (torch, peft) are not in pip-audit's run (their resolution pulls large wheels); Dependabot watches them |
| LLM04 Data and model poisoning | Training data only from pinned public sources with recorded hashes and a provenance manifest; contamination guard; Stage 12's safety task is never trained on (ADR 0005) | A public dataset can contain bad labels; they are the dataset's own and reported as such |
| LLM05 Improper output handling | The strict contract makes anything but one well-formed JSON object invalid; invalid counts as wrong on every metric and, for safety, sends the message to a person | – |
| LLM06 Excessive agency | The model only classifies and extracts; it has no tools and takes no action | – |
| LLM07 System prompt leakage | Prompts hold no secrets and are public in the repo | – |
| LLM08 Vector and embedding weaknesses | No vector store or retrieval in this stage | – |
| LLM09 Misinformation | Every claim in the memo comes from a saved run with a 95% interval; projections are labelled; a small fine-tuned model in the public Space (Phase 4) carries a "may be wrong" note | A valid-looking wrong extraction is possible; the joint exact match rate says how often |
| LLM10 Unbounded consumption | Spend caps with reservation before each call; per-session GPU worst case; the public Space (Phase 4) is CPU-only, free, and rate-limited per visitor | – |

## Known gaps

- RunPod pods have no time-to-live setting (Stage 11). Each pod deletes itself at an in-pod deadline with the
  pod-scoped key RunPod sets inside it (ADR 0015), 5 minutes before the laptop watchdog would. Whether that key may
  delete its pod is not documented; the probe tests it and records the answer. If it may not, the laptop watchdog is
  the only guard: when the laptop is off at the deadline, the pod keeps billing until the next `down`.
- The pod's file token is in the pod's environment for the session; it protects only that session's files and is
  rotated afterwards.
