# Responsible AI notes: NIST AI RMF and the EU AI Act

Stage 15 of a simulated client engagement for a fictional hotel group. These notes map what this stage does to two
common frameworks. They are an engineer's reading, not legal advice.

## NIST AI Risk Management Framework (AI RMF 1.0)

| Function | What it asks | Where this stage does it |
|---|---|---|
| **Govern** | Policies, roles, accountability | Owner approval for every paid or public step; spend caps; ADRs for every major choice; a pre-registered, pinned decision rule; the handoff lists decisions that are the owner's |
| **Map** | Context, intended use, impacts | Model card (intended use, out of scope); data card (sources, licences, what is synthetic); safety kept outside the model (ADR 0005) |
| **Measure** | Test, evaluate, track | Strict contract; accuracy, injection resistance, safety recall, PII leaks, latency, cost; 95% bootstrap intervals; held-out sealed and scored once; planted-bug proofs for every guard |
| **Manage** | Prioritise and act on risks | The decision rule blocks adoption on any safety regression; arm A stays the default until the rule says otherwise; rollback is a route switch |

Generative-AI profile (NIST AI 600-1) risks touched here: **information integrity** (wrong extractions: measured
by joint exact match), **information security** (prompt injection: measured, gated), **data privacy** (synthetic
personal data, leak check, no text in telemetry), **value chain and component integration** (every model, dataset,
image and tool pinned by revision or hash).

## EU AI Act

- **Risk class (my reading):** routing hotel guest requests is not on the Annex III high-risk list, so a deployment
  like this would be minimal or limited risk. A public demo that talks with people carries the **transparency**
  duty (people must be told they are dealing with an AI system); the Phase 4 Space says so on the page.
- **General-purpose AI models:** Qwen3-4B is a general-purpose model released by its provider. Fine-tuning it with
  LoRA on 6,467 short examples uses a tiny fraction of the compute that trained it; the Commission's guidance treats
  a downstream modifier as a new provider only above a substantial share of the original training compute, which
  this is far below. The base provider's documentation duties stay with the base provider.
- **Data governance (spirit of Article 10):** training data provenance is logged (`results/provenance/`), licences
  recorded (data card), contamination removed and reported, and synthetic data limited to personal information and
  labelled.
- **Record keeping:** every run writes a run record (config hash, commit, metrics), spans without content, and a
  spend ledger entry.
